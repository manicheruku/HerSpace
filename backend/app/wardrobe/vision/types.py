"""Data types shared by the vision engine, the analysis pipeline and the API."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Protocol

import numpy as np
from PIL import Image


@dataclass
class Distribution:
    """A probability distribution over labels produced by the vision model."""

    probs: dict[str, float]

    @property
    def top(self) -> tuple[str, float]:
        label = max(self.probs, key=self.probs.get)  # type: ignore[arg-type]
        return label, self.probs[label]

    @property
    def margin(self) -> float:
        ordered = sorted(self.probs.values(), reverse=True)
        return ordered[0] - (ordered[1] if len(ordered) > 1 else 0.0)

    def top_k(self, k: int, min_prob: float = 0.0) -> list[tuple[str, float]]:
        ranked = sorted(self.probs.items(), key=lambda kv: kv[1], reverse=True)
        return [(l, p) for l, p in ranked[:k] if p >= min_prob]


@dataclass
class GarmentAI:
    """Everything the model says about one garment image."""

    embedding: np.ndarray  # L2-normalised, float32
    category: Distribution  # over wardrobe categories
    garment_type: Distribution  # fine-grained: "jeans", "blouse", ...
    pattern: Distribution
    style: Distribution
    occasion: Distribution
    season: Distribution
    scene: Distribution  # "single garment" vs "person wearing outfit"
    model: str
    elapsed_ms: int


@dataclass
class SegmentedGarment:
    """One garment found on a person by the segmentation model."""

    label: str  # SegFormer label, e.g. "Upper-clothes"
    category: str  # wardrobe category: top / bottom / dress / shoes / accessory
    mask: np.ndarray  # bool HxW at the *original* image resolution
    bbox: tuple[int, int, int, int]  # x0, y0, x1, y1
    area_ratio: float
    confidence: float  # mean model probability inside the mask
    touches_border: bool


@dataclass
class PersonSegmentation:
    garments: list[SegmentedGarment]
    person_ratio: float  # share of pixels that are face/hair/skin-ish body parts
    face_found: bool
    model: str
    elapsed_ms: int


class VisionEngine(Protocol):
    """What the rest of the app needs from a vision backend (swappable, testable)."""

    name: str

    def status(self) -> dict: ...

    def analyse_garment(self, img: Image.Image) -> GarmentAI: ...

    def segment_person(self, img: Image.Image) -> PersonSegmentation: ...

    def coordination(self, composites: list[Image.Image]) -> list[float]: ...

    def warm(self) -> None: ...


class VisionUnavailable(RuntimeError):
    """The vision stack isn't installed/enabled on this server."""


@dataclass
class EngineStatus:
    available: bool
    loaded: bool
    loading: bool
    device: str
    models: dict[str, str] = field(default_factory=dict)
    reason: str | None = None
