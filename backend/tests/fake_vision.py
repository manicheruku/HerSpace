"""A deterministic stand-in for the FashionCLIP/SegFormer engine.

The real models are covered by ``scripts/validate_vision.py`` and the opt-in tests in
``test_wardrobe_ai_real.py``. These fakes let the rest of the suite (pipeline,
caching, API, ranking) run in seconds without PyTorch or any download.
"""

from __future__ import annotations

import numpy as np
from PIL import Image

from app.wardrobe.vision.types import (
    Distribution,
    GarmentAI,
    PersonSegmentation,
    SegmentedGarment,
    VisionUnavailable,
)

STYLES = ["casual", "minimal", "elegant", "formal", "sporty", "traditional", "boho", "street", "romantic"]
OCCASIONS = ["casual", "office", "party", "traditional", "date", "travel"]
CATS = ["top", "bottom", "dress", "outerwear", "shoes", "accessory"]
PATTERNS = ["solid", "striped", "checked", "floral", "printed", "textured"]
SEASONS = ["summer", "winter", "spring", "autumn"]


def _peaked(labels: list[str], top: str, p: float = 0.8) -> Distribution:
    rest = (1 - p) / (len(labels) - 1)
    return Distribution({l: (p if l == top else rest) for l in labels})


class FakeEngine:
    name = "fake"

    def __init__(self) -> None:
        self.queue: list[dict] = []
        self.analyse_calls = 0
        self.segment_calls = 0
        self.coordination_calls = 0
        self.composites_scored = 0
        self.available = True
        self.person_photo = False  # makes scene look like a person photo
        self.coord_fn = lambda composite: 0.4

    # -- test helpers
    def next(self, **attrs) -> None:
        self.queue.append(attrs)

    # -- engine API
    def status(self) -> dict:
        return {"available": self.available, "loaded": self.available, "loading": False, "device": "cpu",
                "models": {"vision": "fake-clip", "segmentation": "fake-seg"},
                "reason": None if self.available else "not installed"}

    def warm(self) -> None:
        if not self.available:
            raise VisionUnavailable("AI packages not installed (test)")

    def analyse_garment(self, img: Image.Image) -> GarmentAI:
        self.warm()
        self.analyse_calls += 1
        a = self.queue.pop(0) if self.queue else {}
        rgb = np.asarray(img.convert("RGB").resize((8, 8))).reshape(-1, 3).mean(axis=0)
        emb = np.zeros(512, dtype=np.float32)
        emb[:3] = rgb / (np.linalg.norm(rgb) or 1)
        emb[3] = 0.1
        emb /= np.linalg.norm(emb)
        category = a.get("category", "top")
        gtype = {"top": "t-shirt", "bottom": "jeans", "dress": "dress", "outerwear": "jacket",
                 "shoes": "sneakers", "accessory": "handbag"}[category]
        return GarmentAI(
            embedding=emb,
            category=_peaked(CATS, category, a.get("category_p", 0.9)),
            garment_type=Distribution({gtype: 0.8, "shirt": 0.1, "blouse": 0.1}),
            pattern=_peaked(PATTERNS, a.get("pattern", "solid"), a.get("pattern_p", 0.9)),
            style=_peaked(STYLES, a.get("style", "casual"), a.get("style_p", 0.6)),
            occasion=_peaked(OCCASIONS, a.get("occasion", "casual"), a.get("occasion_p", 0.6)),
            season=_peaked(SEASONS, a.get("season", "summer"), 0.6),
            scene=Distribution({"person": 0.95, "single_garment": 0.05}) if self.person_photo
            else Distribution({"single_garment": 0.95, "person": 0.05}),
            model="fake-clip", elapsed_ms=1,
        )

    def coordination(self, composites: list[Image.Image]) -> list[float]:
        self.warm()
        self.coordination_calls += 1
        self.composites_scored += len(composites)
        return [self.coord_fn(c) for c in composites]

    def segment_person(self, img: Image.Image) -> PersonSegmentation:
        self.warm()
        self.segment_calls += 1
        w, h = img.size
        top = np.zeros((h, w), dtype=bool)
        top[int(h * 0.15): int(h * 0.45), int(w * 0.25): int(w * 0.75)] = True
        bottom = np.zeros((h, w), dtype=bool)
        bottom[int(h * 0.5): int(h * 0.9), int(w * 0.3): int(w * 0.7)] = True
        garments = []
        for label, cat, mask in (("Upper-clothes", "top", top), ("Pants", "bottom", bottom)):
            ys, xs = np.where(mask)
            garments.append(SegmentedGarment(
                label=label, category=cat, mask=mask,
                bbox=(int(xs.min()), int(ys.min()), int(xs.max()) + 1, int(ys.max()) + 1),
                area_ratio=float(mask.mean()), confidence=0.93, touches_border=False,
            ))
        return PersonSegmentation(garments=garments, person_ratio=0.4, face_found=True, model="fake-seg", elapsed_ms=1)
