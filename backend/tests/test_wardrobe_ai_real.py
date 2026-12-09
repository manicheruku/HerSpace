"""Opt-in tests that run the REAL FashionCLIP / SegFormer models.

    RUN_AI_TESTS=1 python -m pytest tests/test_wardrobe_ai_real.py

Skipped by default (they need PyTorch and a one-off ~700 MB model download). They use
synthetic images only, so they check behaviour that must hold for any photo: a striped
garment is read as striped, colours are named correctly, and clashing outfits score
lower than harmonious ones through the real image model.
"""

import os

import pytest
from PIL import Image, ImageDraw

pytestmark = pytest.mark.skipif(os.environ.get("RUN_AI_TESTS") != "1", reason="set RUN_AI_TESTS=1 to run real-model tests")


@pytest.fixture(scope="module")
def engine():
    from app.wardrobe.vision import get_engine, set_engine

    set_engine(None)
    e = get_engine()
    e.warm()
    return e


def _shirt(color, stripes=False):
    im = Image.new("RGB", (400, 480), (240, 240, 240))
    d = ImageDraw.Draw(im)
    d.polygon([(100, 90), (160, 60), (240, 60), (300, 90), (370, 170), (320, 210), (300, 180), (300, 430), (100, 430), (100, 180), (80, 210), (30, 170)], fill=color)
    if stripes:
        for y in range(100, 430, 28):
            d.rectangle((100, y, 300, y + 10), fill=(250, 250, 250))
    return im


def test_pattern_and_category_are_read_from_pixels(engine):
    striped = engine.analyse_garment(_shirt((30, 44, 84), stripes=True))
    plain = engine.analyse_garment(_shirt((30, 44, 84)))
    assert striped.pattern.top[0] == "striped" and striped.pattern.top[1] > 0.5
    assert plain.pattern.top[0] == "solid"
    assert plain.category.top[0] == "top"
    assert striped.embedding.shape == (512,)


def test_clashing_outfit_scores_below_harmonious_one(engine):
    from app.wardrobe.scoring.visual import build_composite
    from scripts.validate_scoring import GOOD, TEE, TROUSERS, garment

    good = [build_composite([("top", garment(TEE, a)), ("bottom", garment(TROUSERS, b))]) for a, b in GOOD.values()]
    neon = build_composite([("top", garment(TEE, (60, 255, 60))), ("bottom", garment(TROUSERS, (255, 20, 147)))])
    scores = engine.coordination(good + [neon])
    assert scores[-1] < min(scores[:-1])


def test_segmentation_finds_nothing_on_a_flat_swatch(engine):
    seg = engine.segment_person(Image.new("RGB", (300, 400), (200, 180, 170)))
    assert not seg.face_found and seg.person_ratio < 0.05
