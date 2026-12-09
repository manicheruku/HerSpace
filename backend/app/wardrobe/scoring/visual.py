"""Visual (image-embedding) coordination for a group of garments.

A neutral composite of the pieces is embedded by FashionCLIP and compared with
text descriptions of coordinated vs. mismatched outfits (see ``prompts.py``).
Results are cached per (item id, item revision) group so each combination is only
ever sent to the model once.
"""

from __future__ import annotations

from collections.abc import Callable

from PIL import Image

from app.wardrobe.scoring.model import ItemView
from app.wardrobe.vision.types import VisionUnavailable

CANVAS = 448
BATCH = 16


def group_key(items) -> str:
    return "-".join(f"{i.id}:{i.revision}" for i in sorted(items, key=lambda i: i.id))


def _fit(img: Image.Image, w: int, h: int) -> Image.Image:
    img = img.convert("RGBA")
    scale = min(w / img.width, h / img.height)
    return img.resize((max(1, int(img.width * scale)), max(1, int(img.height * scale))), Image.LANCZOS)


def build_composite(pieces: list[tuple[str, Image.Image]]) -> Image.Image:
    """Stack the garments on a plain white square the way they'd be worn (top above bottom)."""
    canvas = Image.new("RGB", (CANVAS, CANVAS), (255, 255, 255))
    by_cat = {c: img for c, img in pieces}
    if "dress" in by_cat:
        d = _fit(by_cat["dress"], 300, 420)
        canvas.paste(d, ((CANVAS - d.width) // 2, (CANVAS - d.height) // 2), d)
        return canvas
    top, bottom = by_cat.get("top"), by_cat.get("bottom")
    if top is not None and bottom is not None:
        t = _fit(top, 240, 200)
        b = _fit(bottom, 240, 230)
        total = t.height + b.height - 14
        y0 = (CANVAS - total) // 2
        canvas.paste(b, ((CANVAS - b.width) // 2, y0 + t.height - 14), b)
        canvas.paste(t, ((CANVAS - t.width) // 2, y0), t)
    return canvas


class CachedVisualProvider:
    """Implements ``ranking.VisualProvider`` on top of an engine and a persistent cache."""

    def __init__(
        self,
        engine,
        model: str,
        load_cached: Callable[[list[str]], dict[str, float]],
        save: Callable[[dict[str, float]], None],
        load_images: Callable[[list[int]], dict[int, tuple[str, Image.Image]]],
    ) -> None:
        self._engine = engine
        self.model: str | None = model
        self._load_cached = load_cached
        self._save = save
        self._load_images = load_images
        self.computed = 0
        self.from_cache = 0

    def scores(self, cores: list[tuple[ItemView, ...]]) -> list[float | None]:
        keys = [group_key(c) for c in cores]
        have = self._load_cached(keys)
        self.from_cache = sum(1 for k in set(keys) if k in have)
        missing = [(k, c) for k, c in dict.fromkeys(zip(keys, cores)) if k not in have]
        if missing:
            try:
                ids = sorted({i.id for _, c in missing for i in c})
                images = self._load_images(ids)
                composites = [
                    build_composite([images[i.id] for i in c if i.id in images]) for _, c in missing
                ]
                fresh: dict[str, float] = {}
                for start in range(0, len(composites), BATCH):
                    chunk = composites[start:start + BATCH]
                    for (k, _), raw in zip(missing[start:start + BATCH], self._engine.coordination(chunk)):
                        fresh[k] = raw
                self._save(fresh)
                have.update(fresh)
                self.computed = len(fresh)
            except VisionUnavailable:
                self.model = None
                return [None] * len(cores)
        return [have.get(k) for k in keys]
