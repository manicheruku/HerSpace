"""Pre-download and smoke-test the vision models:  python -m app.wardrobe.vision.download"""

import time

from app.wardrobe.vision import get_engine


def main() -> None:
    engine = get_engine()
    t = time.time()
    engine.warm()
    st = engine.status()
    print(f"Models ready in {time.time() - t:.1f}s on {st['device'].upper()}: {st['models']}")


if __name__ == "__main__":
    main()
