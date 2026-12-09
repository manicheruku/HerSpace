"""Editorial "outfit board" composer built with Pillow.

This lays the user's own garment photos out as a styled flat-lay. It is *not* a
virtual try-on: the garments keep their real colours and are never warped or
recoloured.
"""

from __future__ import annotations

import io
from dataclasses import dataclass

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

from app.wardrobe.analysis import decode

W, H = 1000, 1250
PAPER_TOP = (248, 241, 235)
PAPER_BOTTOM = (238, 227, 220)


@dataclass
class Piece:
    category: str
    image_data: bytes
    has_cutout: bool


def _paper() -> Image.Image:
    ys = np.linspace(0, 1, H, dtype=np.float32)[:, None, None]
    top = np.array(PAPER_TOP, dtype=np.float32)
    bot = np.array(PAPER_BOTTOM, dtype=np.float32)
    arr = (top * (1 - ys) + bot * ys) * np.ones((1, W, 1), dtype=np.float32)
    # Soft vignette so the board feels lit rather than flat.
    xs = np.linspace(-1, 1, W, dtype=np.float32)[None, :]
    yy = np.linspace(-1, 1, H, dtype=np.float32)[:, None]
    vignette = 1 - 0.06 * np.clip(xs**2 + yy**2, 0, 2)
    arr = arr * vignette[:, :, None]
    # Whisper of paper grain.
    grain = np.random.default_rng(11).normal(0, 1.1, (H, W, 1)).astype(np.float32)
    return Image.fromarray(np.clip(arr + grain, 0, 255).astype(np.uint8), "RGB").convert("RGBA")


def _fit(img: Image.Image, max_w: int, max_h: int) -> Image.Image:
    scale = min(max_w / img.width, max_h / img.height)
    size = (max(1, int(img.width * scale)), max(1, int(img.height * scale)))
    return img.resize(size, Image.LANCZOS)


def _shadow(alpha: Image.Image, blur: int, opacity: float) -> Image.Image:
    pad = blur * 3
    canvas = Image.new("L", (alpha.width + pad * 2, alpha.height + pad * 2), 0)
    canvas.paste(alpha, (pad, pad))
    canvas = canvas.filter(ImageFilter.GaussianBlur(blur)).point(lambda v: int(v * opacity))
    shadow = Image.new("RGBA", canvas.size, (70, 50, 55, 0))
    shadow.putalpha(canvas)
    return shadow


def _frame(img: Image.Image) -> Image.Image:
    """Present a rectangular photo as a clean matted print with softly rounded corners."""
    border = max(10, int(min(img.size) * 0.035))
    framed = Image.new("RGBA", (img.width + border * 2, img.height + border * 2), (255, 255, 255, 255))
    framed.paste(img.convert("RGBA"), (border, border))
    mask = Image.new("L", framed.size, 0)
    ImageDraw.Draw(mask).rounded_rectangle((0, 0, framed.width - 1, framed.height - 1), radius=10, fill=255)
    framed.putalpha(mask)
    return framed


def _place(canvas: Image.Image, img: Image.Image, cx: int, cy: int, rotate: float = 0.0) -> None:
    if rotate:
        img = img.rotate(rotate, resample=Image.BICUBIC, expand=True)
    blur = max(10, int(min(img.size) * 0.035))
    shadow = _shadow(img.split()[3], blur, 0.34)
    canvas.alpha_composite(*_clip(shadow, cx - shadow.width // 2 + 6, cy - shadow.height // 2 + 14))
    canvas.alpha_composite(*_clip(img, cx - img.width // 2, cy - img.height // 2))


def _clip(layer: Image.Image, x: int, y: int) -> tuple[Image.Image, tuple[int, int]]:
    """Crop a layer so alpha_composite never receives an out-of-canvas offset."""
    left, top = max(0, -x), max(0, -y)
    right = min(layer.width, W - x)
    bottom = min(layer.height, H - y)
    if right <= left or bottom <= top:
        return Image.new("RGBA", (1, 1), (0, 0, 0, 0)), (0, 0)
    return layer.crop((left, top, right, bottom)), (x + left, y + top)


def _prepare(piece: Piece, max_w: int, max_h: int) -> Image.Image:
    img = _fit(decode(piece.image_data), max_w, max_h)
    return img if piece.has_cutout else _frame(img)


def compose(pieces: list[Piece], *, width: int = 800) -> bytes:
    """Compose a board from ordered pieces and return JPEG bytes."""
    by_cat: dict[str, list[Piece]] = {}
    for p in pieces:
        by_cat.setdefault(p.category, []).append(p)

    canvas = _paper()
    side = bool(by_cat.get("shoes") or by_cat.get("accessory"))
    main_x = 410 if side else 500
    all_cut = all(p.has_cutout for p in pieces)
    centre_y = 600

    dress = by_cat.get("dress", [None])[0]
    top = by_cat.get("top", [None])[0]
    bottom = by_cat.get("bottom", [None])[0]

    # Where the main garment(s) end up, so the outer layer can sit behind them.
    layers: list[tuple[Image.Image, int, int]] = []
    if dress is not None:
        img = _prepare(dress, 640, 980)
        layers.append((img, main_x + (40 if by_cat.get("outerwear") else 0), centre_y))
    elif top is not None and bottom is not None:
        t_img = _prepare(top, 620, 560)
        b_img = _prepare(bottom, 560, 600)
        # Cut-outs overlap a little like a real flat-lay; framed prints just sit apart.
        gap = -int(0.12 * min(t_img.height, b_img.height)) if all_cut else 28
        total = t_img.height + b_img.height + gap
        limit = 1020
        if total > limit:
            k = limit / total
            t_img = t_img.resize((int(t_img.width * k), int(t_img.height * k)), Image.LANCZOS)
            b_img = b_img.resize((int(b_img.width * k), int(b_img.height * k)), Image.LANCZOS)
            gap = int(gap * k)
            total = t_img.height + b_img.height + gap
        y0 = (H - total) // 2 + 10
        layers.append((b_img, main_x + 24, y0 + t_img.height + gap + b_img.height // 2))
        layers.append((t_img, main_x - 12, y0 + t_img.height // 2))

    # Back layer: outerwear peeks out behind the main pieces.
    for outer in by_cat.get("outerwear", [])[:1]:
        img = _prepare(outer, 470, 560)
        anchor_y = layers[-1][2] if layers else centre_y
        _place(canvas, img, main_x - (110 if side else 140), min(anchor_y + 20, 640), rotate=3.5)

    for img, cx, cy in layers:
        _place(canvas, img, cx, cy)

    for shoe in by_cat.get("shoes", [])[:1]:
        img = _prepare(shoe, 290, 230)
        _place(canvas, img, 810, 1060, rotate=-4)

    accessories = by_cat.get("accessory", [])[:3]
    spots = [(820, 250), (830, 480), (815, 700)]
    for acc, (ax, ay) in zip(accessories, spots):
        img = _prepare(acc, 210, 210)
        _place(canvas, img, ax, ay, rotate=3 if ay % 2 else -3)

    out = canvas.convert("RGB")
    if width != W:
        out = out.resize((width, int(H * width / W)), Image.LANCZOS)
    buf = io.BytesIO()
    out.save(buf, "JPEG", quality=88, optimize=True)
    return buf.getvalue()
