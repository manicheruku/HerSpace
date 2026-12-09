"""Check that the compatibility score is meaningful, using the REAL FashionCLIP model.

    python scripts/validate_scoring.py

Builds simple garment silhouettes in colours that stylists agree on (classic neutrals and
soft pairings vs. neon clashes), scores every pair with the production scoring engine
(real model for the visual factor) and reports whether harmonious pairs outrank clashing
ones. The garments are synthetic shapes, so this validates the *colour/coordination*
behaviour, not fabric or fit; run `validate_vision.py` on real photos for the rest.
"""

import sys
from datetime import date
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.wardrobe import color as colorlib  # noqa: E402
from app.wardrobe.scoring.config import ScoringConfig  # noqa: E402
from app.wardrobe.scoring.engine import score_core  # noqa: E402
from app.wardrobe.scoring.model import Context, ItemView, PaletteColor  # noqa: E402
from app.wardrobe.scoring.visual import build_composite  # noqa: E402
from app.wardrobe.vision import get_engine  # noqa: E402

TEE = [(150, 150), (230, 110), (300, 140), (370, 110), (450, 150), (540, 250), (480, 300), (440, 260), (440, 640), (160, 640), (160, 260), (120, 300), (60, 250)]
TROUSERS = [(170, 100), (430, 100), (450, 700), (330, 700), (300, 300), (270, 700), (150, 700)]


def garment(poly, rgb):
    im = Image.new("RGBA", (600, 800), (0, 0, 0, 0))
    ImageDraw.Draw(im).polygon(poly, fill=rgb + (255,))
    return im.crop(im.getbbox())


def view(i, cat, rgb):
    hexv = "#%02x%02x%02x" % rgb
    c = colorlib.describe(hexv)
    return ItemView(
        id=i, revision=1, name=f"{c.name} {cat}", category=cat, garment_type=None, palette=(PaletteColor(c, 1.0),),
        pattern="solid", pattern_probs={}, pattern_confirmed=True, style_probs={"casual": 1.0}, style_confirmed=True,
        occasion_probs={"casual": 1.0}, occasion_confirmed=True, seasons=frozenset(), last_worn_on=None, wear_count=0, ai_used=True,
    )


GOOD = {
    "cream + black": ((240, 228, 205), (30, 30, 34)),
    "white + navy": ((250, 250, 250), (25, 35, 80)),
    "lavender + beige": ((196, 176, 226), (214, 192, 160)),
    "blush + denim": ((244, 196, 208), (72, 104, 152)),
    "grey + black": ((150, 150, 155), (30, 30, 34)),
    "olive + cream": ((120, 128, 80), (240, 228, 205)),
}
BAD = {
    "neon green + hot pink": ((60, 255, 60), (255, 20, 147)),
    "orange + purple": ((255, 140, 0), (128, 0, 160)),
    "red + neon green": ((230, 20, 20), (50, 255, 50)),
    "yellow + magenta": ((255, 240, 0), (255, 0, 200)),
    "cyan + orange": ((0, 230, 255), (255, 110, 0)),
    "red + pink": ((220, 20, 30), (255, 150, 190)),
}


def main() -> None:
    engine = get_engine()
    engine.warm()
    cfg = ScoringConfig()
    ctx = Context(today=date.today(), season="summer")

    def score_all(pairs):
        names = list(pairs)
        comps = [build_composite([("top", garment(TEE, pairs[n][0])), ("bottom", garment(TROUSERS, pairs[n][1]))]) for n in names]
        raws = engine.coordination(comps)
        out = {}
        for n, raw in zip(names, raws):
            top, bottom = view(1, "top", pairs[n][0]), view(2, "bottom", pairs[n][1])
            out[n] = (score_core([top, bottom], [], ctx, cfg, visual_raw=raw), raw)
        return out

    good, bad = score_all(GOOD), score_all(BAD)
    print(f"weights: {cfg.normalised()}\n")
    for title, res in (("HARMONIOUS", good), ("CLASHING", bad)):
        print(title)
        for n, (s, raw) in res.items():
            f = {x.name: x.value for x in s.factors}
            print(f"  {n:24s} {s.score:5.1f}/100   colour {f['color']:.2f}  visual {f['visual']:.2f} (raw {raw:.2f})")
    g = [s.score for s, _ in good.values()]
    b = [s.score for s, _ in bad.values()]
    print(f"\nmean harmonious {np.mean(g):.1f}   mean clashing {np.mean(b):.1f}   gap {np.mean(g) - np.mean(b):.1f}")
    print(f"worst harmonious {min(g):.1f}  >  best clashing {max(b):.1f} ?  {'YES' if min(g) > max(b) else 'NO (overlap)'}")
    pairs = [(gs, bs) for gs in g for bs in b]
    auc = np.mean([1.0 if gs > bs else 0.5 if gs == bs else 0.0 for gs, bs in pairs])
    print(f"ranking accuracy (harmonious above clashing, all {len(pairs)} pairs): {auc:.0%}")

    # visual-only ablation: how much does the image model alone separate the two groups?
    gv = [raw for _, raw in good.values()]
    bv = [raw for _, raw in bad.values()]
    vauc = np.mean([1.0 if x > y else 0.5 if x == y else 0.0 for x in gv for y in bv])
    print(f"image model alone (raw coordination): ranking accuracy {vauc:.0%}")
    no_visual = ScoringConfig(weights={"color": 0.3, "style": 0.2, "pattern": 0.15, "occasion": 0.1})
    cg = [score_core([view(1, "top", GOOD[n][0]), view(2, "bottom", GOOD[n][1])], [], ctx, no_visual, visual_raw=None).score for n in GOOD]
    cb = [score_core([view(1, "top", BAD[n][0]), view(2, "bottom", BAD[n][1])], [], ctx, no_visual, visual_raw=None).score for n in BAD]
    cauc = np.mean([1.0 if x > y else 0.5 if x == y else 0.0 for x in cg for y in cb])
    print(f"colour theory alone (no image model): ranking accuracy {cauc:.0%}")


if __name__ == "__main__":
    main()
