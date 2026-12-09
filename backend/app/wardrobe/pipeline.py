"""Clothing photo analysis pipeline for both upload modes.

Mode A: a photo of a single garment  -> background tidy -> FashionCLIP -> attributes.
Mode B: a photo of a person wearing an outfit -> SegFormer splits it into garments
        -> each garment is cut out and analysed on its own -> review.

Results are held in a short-lived per-process session so saving a reviewed garment
reuses the analysis instead of running the models a second time.
"""

from __future__ import annotations

import hashlib
import secrets
import threading
import time
from collections import OrderedDict
from dataclasses import dataclass, field

import numpy as np
from PIL import Image, ImageFilter

from app.wardrobe import analysis, attributes
from app.wardrobe.vision import get_engine
from app.wardrobe.vision.types import GarmentAI, VisionUnavailable

SESSION_TTL_SECONDS = 20 * 60
MAX_SESSIONS = 24


@dataclass
class Candidate:
    key: str
    source: str  # item_photo | outfit_photo_extract | manual_crop
    label: str
    image: Image.Image  # RGBA cutout (or RGB when no cutout)
    has_cutout: bool
    ai: GarmentAI | None
    suggestion: attributes.Suggestion
    seg_confidence: float | None = None
    warnings: list[str] = field(default_factory=list)
    bbox: tuple[int, int, int, int] | None = None  # in original-image pixels


@dataclass
class Session:
    token: str
    user_id: int
    digest: str
    original: Image.Image
    mode: str
    candidates: dict[str, Candidate] = field(default_factory=dict)
    scene: dict[str, float] = field(default_factory=dict)
    person_detected: bool = False
    ai_status: str = "unavailable"
    notes: list[str] = field(default_factory=list)
    timings: dict[str, int] = field(default_factory=dict)
    created: float = field(default_factory=time.time)


class SessionStore:
    """Tiny TTL+LRU store. Per process: if it is empty the client simply re-uploads."""

    def __init__(self) -> None:
        self._items: OrderedDict[str, Session] = OrderedDict()
        self._lock = threading.Lock()

    def put(self, s: Session) -> None:
        with self._lock:
            self._purge()
            self._items[s.token] = s
            while len(self._items) > MAX_SESSIONS:
                self._items.popitem(last=False)

    def get(self, token: str, user_id: int) -> Session | None:
        with self._lock:
            self._purge()
            s = self._items.get(token)
            if s is None or s.user_id != user_id:
                return None
            self._items.move_to_end(token)
            return s

    def find(self, user_id: int, digest: str, mode: str) -> Session | None:
        with self._lock:
            self._purge()
            for s in reversed(self._items.values()):
                if s.user_id == user_id and s.digest == digest and s.mode == mode:
                    return s
        return None

    def _purge(self) -> None:
        now = time.time()
        for token in [t for t, s in self._items.items() if now - s.created > SESSION_TTL_SECONDS]:
            del self._items[token]


store = SessionStore()


# --------------------------------------------------------------------------- #
def _engine_or_none():
    engine = get_engine()
    try:
        engine.warm()
        return engine
    except VisionUnavailable:
        return None


def _analyse_cutout(
    image: Image.Image, *, forced_category: str | None = None, engine=None
) -> tuple[GarmentAI | None, attributes.Suggestion]:
    palette = attributes.palette_from_clusters(analysis.dominant_colors(image))
    ai = None
    if engine is not None:
        ai = engine.analyse_garment(image)
    return ai, attributes.suggest(ai, palette, forced_category=forced_category)


def analyse_single(img: Image.Image, *, tidy_background: bool = True, engine=None) -> Candidate:
    """Mode A for one image."""
    cutout = analysis.remove_background(img) if tidy_background else None
    final = cutout if cutout is not None else img
    ai, sug = _analyse_cutout(final, engine=engine)
    warnings = list(sug.reasons)
    if cutout is None and tidy_background:
        warnings.append("Background left as photographed (it wasn't plain enough to remove reliably).")
    return Candidate(
        key="a", source="item_photo", label="Garment", image=final, has_cutout=cutout is not None,
        ai=ai, suggestion=sug, warnings=warnings,
    )


def _cutout_from_mask(img: Image.Image, mask: np.ndarray, bbox) -> Image.Image:
    alpha = Image.fromarray((mask * 255).astype(np.uint8), "L").copy()
    alpha = alpha.filter(ImageFilter.MedianFilter(5)).filter(ImageFilter.GaussianBlur(1.0))
    rgba = img.convert("RGBA")
    rgba.putalpha(alpha)
    x0, y0, x1, y1 = bbox
    pad = 6
    x0, y0 = max(0, x0 - pad), max(0, y0 - pad)
    x1, y1 = min(img.width, x1 + pad), min(img.height, y1 + pad)
    return rgba.crop((x0, y0, x1, y1))


_LABELS = {"top": "Top", "bottom": "Bottom", "dress": "Dress", "shoes": "Shoes", "accessory": "Accessory"}


def extract_outfit(img: Image.Image, engine) -> tuple[list[Candidate], dict]:
    """Mode B: split a person photo into separate garments."""
    seg = engine.segment_person(img)
    candidates: list[Candidate] = []
    seen_cat: dict[str, int] = {}
    for g in seg.garments:
        if g.category == "accessory" and g.area_ratio < 0.03:
            continue
        cutout = _cutout_from_mask(img, g.mask, g.bbox)
        if min(cutout.size) < 40:
            continue
        ai, sug = _analyse_cutout(cutout, forced_category=g.category, engine=engine)
        warnings = list(sug.reasons)
        if g.touches_border:
            warnings.append("Part of this garment is cut off by the photo's edge.")
        if g.confidence < 0.7:
            warnings.append(f"The segmentation model is only {g.confidence:.0%} sure where this garment ends.")
        seen_cat[g.category] = seen_cat.get(g.category, 0) + 1
        n = seen_cat[g.category]
        sug.needs_review = sug.needs_review or g.confidence < 0.7 or g.touches_border
        candidates.append(Candidate(
            key=f"g{len(candidates) + 1}", source="outfit_photo_extract",
            label=_LABELS.get(g.category, "Garment") + ("" if n == 1 else f" {n}"),
            image=cutout, has_cutout=True, ai=ai, suggestion=sug,
            seg_confidence=round(g.confidence, 3), warnings=warnings, bbox=g.bbox,
        ))
    info = {"person_ratio": seg.person_ratio, "face_found": seg.face_found, "ms": seg.elapsed_ms, "model": seg.model}
    return candidates, info


def crop_manual(session: Session, box: tuple[float, float, float, float], engine) -> Candidate:
    """Analyse a user-drawn rectangle (normalised 0-1 coordinates) of the original photo."""
    img = session.original
    x0, y0, x1, y1 = box
    px = (int(x0 * img.width), int(y0 * img.height), int(x1 * img.width), int(y1 * img.height))
    if px[2] - px[0] < 40 or px[3] - px[1] < 40:
        raise ValueError("That selection is too small.")
    crop = img.crop(px)
    cutout = analysis.remove_background(crop)
    final = cutout if cutout is not None else crop
    ai, sug = _analyse_cutout(final, engine=engine)
    n = len([c for c in session.candidates.values() if c.source == "manual_crop"]) + 1
    return Candidate(
        key=f"m{n}", source="manual_crop", label="Your selection", image=final,
        has_cutout=cutout is not None, ai=ai, suggestion=sug, warnings=list(sug.reasons), bbox=px,
    )


def analyse_upload(data: bytes, user_id: int, mode: str, tidy_background: bool = True) -> Session:
    """Run the pipeline for an upload (``mode`` is ``item`` or ``outfit``)."""
    img = analysis.open_image(data)
    digest = hashlib.sha256(data).hexdigest()
    cached = store.find(user_id, digest, mode)
    if cached is not None:
        return cached  # same photo, same mode: models are not run again

    engine = _engine_or_none()
    t0 = time.time()
    session = Session(
        token=secrets.token_urlsafe(16), user_id=user_id, digest=digest, original=img, mode=mode,
        ai_status="ready" if engine is not None else "unavailable",
    )
    if engine is None:
        session.notes.append("The AI model isn't available on this server. Colours were read from the pixels; please fill in the rest.")

    if mode == "outfit":
        if engine is None:
            session.notes.append("Outfit-photo splitting needs the segmentation model. Draw a box around each garment instead.")
        else:
            cands, info = extract_outfit(img, engine)
            session.person_detected = info["face_found"] or info["person_ratio"] > 0.1
            session.timings["segmentation_ms"] = info["ms"]
            if not session.person_detected:
                session.notes.append("I couldn't find a person in this photo. Try single-item mode, or draw a box around the garment.")
            elif not cands:
                session.notes.append("I couldn't separate any garments reliably. Draw a box around the top and the bottom instead.")
            else:
                cats = {c.suggestion.category.value for c in cands}
                if "top" not in cats and "dress" not in cats:
                    session.notes.append("No top was found. You can draw a box around it.")
                if "bottom" not in cats and "dress" not in cats:
                    session.notes.append("No bottom was found. You can draw a box around it.")
            session.candidates = {c.key: c for c in cands}
            scene = engine.analyse_garment(img).scene
            session.scene = dict(scene.probs)
    else:
        cand = analyse_single(img, tidy_background=tidy_background, engine=engine)
        session.candidates = {cand.key: cand}
        if cand.ai is not None:
            session.scene = dict(cand.ai.scene.probs)
            session.timings["analysis_ms"] = cand.ai.elapsed_ms
            if cand.ai.scene.probs.get("person", 0) > 0.8:
                # The scene classifier only suspects a person; segmentation confirms it
                # (a face plus clothing), so close-ups of shoes etc. aren't misflagged.
                seg = engine.segment_person(img)
                session.person_detected = seg.face_found and any(
                    g.category in ("top", "bottom", "dress") for g in seg.garments)
                session.timings["segmentation_ms"] = seg.elapsed_ms
    if mode == "item" and session.person_detected:
        for cand in session.candidates.values():
            cand.warnings.insert(0, "This looks like a photo of a person wearing an outfit. "
                                    "Switch to outfit-photo mode to save the top and bottom separately.")
            cand.suggestion.needs_review = True
    session.timings["total_ms"] = int((time.time() - t0) * 1000)
    store.put(session)
    return session
