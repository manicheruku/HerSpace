"""Run the real vision models over a folder of photos and print what they extract.

    python scripts/validate_vision.py <folder-with-jpgs>

Use it to sanity-check the zero-shot prompts after changing them, or to see how
the models behave on your own wardrobe photos. Needs the AI packages installed.
"""

import sys
import time
from pathlib import Path

from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.wardrobe import analysis  # noqa: E402
from app.wardrobe.vision import get_engine  # noqa: E402


def fmt(dist, k=2):
    return ", ".join(f"{l} {p:.0%}" for l, p in dist.top_k(k))


def main(folder: str) -> None:
    engine = get_engine()
    t = time.time()
    engine.warm()
    print(f"models ready in {time.time() - t:.1f}s: {engine.status()['models']}\n")
    for path in sorted(Path(folder).glob("*.jp*g")):
        img = analysis.open_image(path.read_bytes())
        ai = engine.analyse_garment(img)
        seg = engine.segment_person(img)
        print(f"== {path.name} ({ai.elapsed_ms} ms clip, {seg.elapsed_ms} ms seg)")
        print(f"   scene     : {fmt(ai.scene)}")
        print(f"   category  : {fmt(ai.category)} | type: {fmt(ai.garment_type, 3)}")
        print(f"   pattern   : {fmt(ai.pattern)}")
        print(f"   style     : {fmt(ai.style, 3)}")
        print(f"   occasion  : {fmt(ai.occasion, 3)}")
        print(f"   season    : {fmt(ai.season, 2)}")
        print(f"   person    : ratio {seg.person_ratio:.0%}, face={seg.face_found}")
        for g in seg.garments:
            print(f"     - {g.label:14s} -> {g.category:9s} area {g.area_ratio:.1%} conf {g.confidence:.2f} border={g.touches_border}")
        print()


if __name__ == "__main__":
    main(sys.argv[1])
