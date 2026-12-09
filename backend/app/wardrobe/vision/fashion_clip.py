"""Local FashionCLIP + SegFormer vision engine (CPU, open-source, no API).

* **FashionCLIP** (``patrickjohncyh/fashion-clip``, a CLIP ViT-B/32 fine-tuned on
  fashion catalogue data) turns a garment photo into a 512-d embedding and scores it
  zero-shot against text descriptions of categories, patterns, styles, occasions and
  seasons.
* **SegFormer-B2 clothes** (``mattmdjaga/segformer_b2_clothes``) labels every pixel of
  a person photo (upper clothes, pants, skirt, dress, shoes, bag, ...), which is how a
  full-outfit photo is split into separate garments.

Both are loaded lazily, once per process, and guarded by a lock because the same
model object serves every request.
"""

from __future__ import annotations

import logging
import threading
import time

import numpy as np
from PIL import Image

from app.core.config import settings
from app.wardrobe.vision import prompts
from app.wardrobe.vision.types import (
    Distribution,
    GarmentAI,
    PersonSegmentation,
    SegmentedGarment,
    VisionUnavailable,
)

log = logging.getLogger(__name__)

# SegFormer label id -> wardrobe category (hat/hair/face/arms/legs are not garments).
_SEG_CATEGORY = {
    4: ("Upper-clothes", "top"),
    5: ("Skirt", "bottom"),
    6: ("Pants", "bottom"),
    7: ("Dress", "dress"),
    9: ("Left-shoe", "shoes"),
    10: ("Right-shoe", "shoes"),
    16: ("Bag", "accessory"),
    17: ("Scarf", "accessory"),
}
_FACE_ID, _HAIR_ID, _BG_ID = 11, 2, 0
MIN_AREA_RATIO = 0.015


def _softmax(x: np.ndarray) -> np.ndarray:
    e = np.exp(x - x.max())
    return e / e.sum()


def _logsumexp(x: np.ndarray) -> float:
    m = float(x.max())
    return m + float(np.log(np.exp(x - m).sum()))


def square_on_white(img: Image.Image) -> Image.Image:
    """CLIP centre-crops to a square, so pad instead to avoid cutting garments off."""
    if img.mode == "RGBA":
        bg = Image.new("RGB", img.size, (255, 255, 255))
        bg.paste(img, mask=img.split()[3])
        img = bg
    else:
        img = img.convert("RGB")
    side = max(img.size)
    canvas = Image.new("RGB", (side, side), (255, 255, 255))
    canvas.paste(img, ((side - img.width) // 2, (side - img.height) // 2))
    return canvas


class FashionClipEngine:
    name = "FashionCLIP + SegFormer (CPU)"

    def __init__(self) -> None:
        self._lock = threading.RLock()
        self._infer_lock = threading.Lock()
        self._loading = False
        self._loaded = False
        self._error: str | None = None
        self._clip = None
        self._proc = None
        self._seg = None
        self._seg_proc = None
        self._torch = None
        self._text: dict[str, tuple[list[str], list[list[int]], np.ndarray]] = {}
        self._scale = 100.0

    # ---------------------------------------------------------------- state
    def status(self) -> dict:
        reason: str | None = None
        installed = True
        try:
            import torch  # noqa: F401
            import transformers  # noqa: F401
        except Exception as exc:  # noqa: BLE001
            installed = False
            reason = f"AI packages not installed ({exc.__class__.__name__})"
        if not settings.wardrobe_ai_enabled:
            reason = "disabled by configuration"
        elif installed:
            reason = self._error
        return {
            "available": installed and settings.wardrobe_ai_enabled and self._error is None,
            "loaded": self._loaded,
            "loading": self._loading,
            "device": "cpu",
            "models": {"vision": settings.wardrobe_clip_model, "segmentation": settings.wardrobe_seg_model},
            "reason": reason,
        }

    def warm(self) -> None:
        self._ensure_loaded()

    def _ensure_loaded(self) -> None:
        if self._loaded:
            return
        with self._lock:
            if self._loaded:
                return
            if not settings.wardrobe_ai_enabled:
                raise VisionUnavailable("AI analysis is disabled on this server.")
            self._loading = True
            try:
                import torch
                from transformers import (
                    CLIPModel,
                    CLIPProcessor,
                    SegformerForSemanticSegmentation,
                    SegformerImageProcessor,
                )

                torch.set_num_threads(max(1, settings.wardrobe_torch_threads))
                t0 = time.time()
                self._torch = torch
                self._clip = CLIPModel.from_pretrained(settings.wardrobe_clip_model).eval()
                self._proc = CLIPProcessor.from_pretrained(settings.wardrobe_clip_model)
                self._seg = SegformerForSemanticSegmentation.from_pretrained(settings.wardrobe_seg_model).eval()
                self._seg_proc = SegformerImageProcessor.from_pretrained(settings.wardrobe_seg_model)
                self._scale = float(self._clip.logit_scale.exp().item())
                self._build_text_index()
                self._loaded = True
                log.info("Wardrobe vision models ready in %.1fs", time.time() - t0)
            except ImportError as exc:
                self._error = f"AI packages not installed ({exc})"
                raise VisionUnavailable(self._error) from exc
            except Exception as exc:  # noqa: BLE001 - e.g. no network for first download
                self._error = f"Couldn't load the vision models: {exc}"
                log.exception("Wardrobe vision load failed")
                raise VisionUnavailable(self._error) from exc
            finally:
                self._loading = False

    # ------------------------------------------------------------ embeddings
    def _embed_text(self, texts: list[str]) -> np.ndarray:
        torch = self._torch
        tok = self._proc.tokenizer(texts, padding=True, return_tensors="pt")
        with torch.inference_mode():
            out = self._clip.text_model(**tok)
            emb = self._clip.text_projection(out.pooler_output)
            emb = emb / emb.norm(dim=-1, keepdim=True)
        return emb.cpu().numpy().astype(np.float32)

    def _embed_images(self, images: list[Image.Image]) -> np.ndarray:
        torch = self._torch
        pix = self._proc.image_processor(images=[square_on_white(i) for i in images], return_tensors="pt")
        with torch.inference_mode():
            out = self._clip.vision_model(pixel_values=pix["pixel_values"])
            emb = self._clip.visual_projection(out.pooler_output)
            emb = emb / emb.norm(dim=-1, keepdim=True)
        return emb.cpu().numpy().astype(np.float32)

    def _build_text_index(self) -> None:
        def index(sets: dict[str, list[str]]):
            labels, groups, texts = [], [], []
            for label, descs in sets.items():
                labels.append(label)
                groups.append([len(texts) + i for i in range(len(descs))])
                texts.extend(prompts.TEMPLATE.format(d) for d in descs)
            return labels, groups, self._embed_text(texts)

        self._text["garment_type"] = index({k: [v[1]] for k, v in prompts.GARMENT_TYPES.items()})
        self._text["scene"] = index({k: [v] for k, v in prompts.SCENES.items()})
        self._text["pattern"] = index(prompts.PATTERNS)
        self._text["style"] = index(prompts.STYLES)
        self._text["occasion"] = index(prompts.OCCASIONS)
        self._text["season"] = index(prompts.SEASONS)
        self._text["coord_pos"] = index({"p": prompts.COORDINATION_POSITIVE})
        self._text["coord_neg"] = index({"n": prompts.COORDINATION_NEGATIVE})

    # Style / occasion / season are fuzzy, overlapping concepts: at CLIP's native
    # temperature a single prompt often wins with 95%+ on thin evidence, so those sets
    # use a softer temperature. Category, type, pattern and scene stay sharp.
    _SOFT = {"style": 0.3, "occasion": 0.3, "season": 0.3}

    def _classify(self, emb: np.ndarray, name: str) -> Distribution:
        labels, groups, mat = self._text[name]
        logits = self._scale * self._SOFT.get(name, 1.0) * (mat @ emb)
        per_label = np.array([_logsumexp(logits[g]) - np.log(len(g)) for g in groups])
        probs = _softmax(per_label)
        return Distribution({l: float(p) for l, p in zip(labels, probs)})

    # ----------------------------------------------------------- public API
    def analyse_garment(self, img: Image.Image) -> GarmentAI:
        self._ensure_loaded()
        t0 = time.time()
        with self._infer_lock:
            emb = self._embed_images([img])[0]
        gtype = self._classify(emb, "garment_type")
        cat: dict[str, float] = {}
        for label, p in gtype.probs.items():
            c = prompts.GARMENT_TYPES[label][0]
            cat[c] = cat.get(c, 0.0) + p
        return GarmentAI(
            embedding=emb,
            category=Distribution(cat),
            garment_type=gtype,
            pattern=self._classify(emb, "pattern"),
            style=self._classify(emb, "style"),
            occasion=self._classify(emb, "occasion"),
            season=self._classify(emb, "season"),
            scene=self._classify(emb, "scene"),
            model=settings.wardrobe_clip_model,
            elapsed_ms=int((time.time() - t0) * 1000),
        )

    def coordination(self, composites: list[Image.Image]) -> list[float]:
        """P(outfit reads as coordinated) for each composite image, in [0, 1]."""
        if not composites:
            return []
        self._ensure_loaded()
        with self._infer_lock:
            embs = self._embed_images(composites)
        _, pg, pm = self._text["coord_pos"]
        _, ng, nm = self._text["coord_neg"]
        out = []
        for e in embs:
            pos = self._scale * (pm @ e)
            neg = self._scale * (nm @ e)
            two = np.array([_logsumexp(pos) - np.log(len(pos)), _logsumexp(neg) - np.log(len(neg))])
            out.append(float(_softmax(two)[0]))
        return out

    def segment_person(self, img: Image.Image) -> PersonSegmentation:
        self._ensure_loaded()
        torch = self._torch
        t0 = time.time()
        rgb = img.convert("RGB")
        w, h = rgb.size
        with self._infer_lock, torch.inference_mode():
            inputs = self._seg_proc(images=rgb, return_tensors="pt")
            logits = self._seg(**inputs).logits
            up = torch.nn.functional.interpolate(logits, size=(h, w), mode="bilinear", align_corners=False)
            probs = up.softmax(dim=1)[0].cpu().numpy()  # C,H,W
        labels = probs.argmax(axis=0)

        garments: list[SegmentedGarment] = []
        shoe_masks = []
        for lid, (seg_label, category) in _SEG_CATEGORY.items():
            mask = labels == lid
            if category == "shoes":
                shoe_masks.append((lid, mask))
                continue
            garments.append(self._to_garment(seg_label, category, mask, probs[lid], w, h))
        if shoe_masks:
            combined = np.zeros_like(labels, dtype=bool)
            conf_map = np.zeros(labels.shape, dtype=np.float32)
            for lid, m in shoe_masks:
                combined |= m
                conf_map = np.maximum(conf_map, probs[lid])
            garments.append(self._to_garment("Shoes", "shoes", combined, conf_map, w, h))
        garments = [g for g in garments if g is not None and g.area_ratio >= MIN_AREA_RATIO]
        garments.sort(key=lambda g: g.area_ratio, reverse=True)

        person = float((labels != _BG_ID).mean())
        face = float((labels == _FACE_ID).mean()) > 0.002
        return PersonSegmentation(
            garments=garments,
            person_ratio=person,
            face_found=face,
            model=settings.wardrobe_seg_model,
            elapsed_ms=int((time.time() - t0) * 1000),
        )

    @staticmethod
    def _to_garment(seg_label, category, mask, prob_map, w, h) -> SegmentedGarment | None:
        if not mask.any():
            return None
        ys, xs = np.where(mask)
        x0, x1, y0, y1 = int(xs.min()), int(xs.max()) + 1, int(ys.min()), int(ys.max()) + 1
        area = float(mask.mean())
        conf = float(prob_map[mask].mean())
        margin = 3
        touches = x0 <= margin or y0 <= margin or x1 >= w - margin or y1 >= h - margin
        return SegmentedGarment(
            label=seg_label, category=category, mask=mask, bbox=(x0, y0, x1, y1),
            area_ratio=area, confidence=conf, touches_border=touches,
        )
