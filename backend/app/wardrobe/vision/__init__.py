"""Vision engine registry: one process-wide engine, swappable for tests."""

from __future__ import annotations

import threading

from app.wardrobe.vision.types import VisionEngine

_engine: VisionEngine | None = None
_lock = threading.Lock()


def get_engine() -> VisionEngine:
    global _engine
    if _engine is None:
        with _lock:
            if _engine is None:
                from app.wardrobe.vision.fashion_clip import FashionClipEngine

                _engine = FashionClipEngine()
    return _engine


def set_engine(engine: VisionEngine | None) -> None:
    """Install a custom engine (tests) or reset to the default with ``None``."""
    global _engine
    _engine = engine
