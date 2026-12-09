"""Image ingestion and analysis for clothing photos.

Everything here is free and local (Pillow + numpy): validation, EXIF rotation,
a conservative background tidy-up, dominant-colour extraction and metadata
*suggestions*. Suggestions are only hints; the user always has the final say.
"""

from __future__ import annotations

import io
import os
import re
from dataclasses import dataclass, field

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageOps, UnidentifiedImageError

from app.wardrobe.color import name_color, rgb_to_hex
from app.wardrobe.vocab import CATEGORY_KEYWORDS

MAX_UPLOAD_BYTES = 8 * 1024 * 1024
ALLOWED_FORMATS = {"JPEG", "PNG", "WEBP", "MPO"}  # MPO = some phone JPEGs
MAX_PIXELS = 40_000_000
FULL_EDGE = 1100
THUMB_EDGE = 420

Image.MAX_IMAGE_PIXELS = MAX_PIXELS


class InvalidImageError(ValueError):
    """The upload is not a usable image."""


@dataclass
class Suggestion:
    """Metadata hints derived from a photo."""

    category: str | None = None
    category_confidence: str = "none"  # "none" | "low" | "high"
    primary_hex: str = "#999999"
    primary_color: str = "grey"
    secondary_hex: str | None = None
    secondary_color: str | None = None
    pattern: str = "solid"
    name: str = ""
    has_cutout: bool = False
    notes: list[str] = field(default_factory=list)


@dataclass
class ProcessedImage:
    image: Image.Image  # RGBA if a cutout was made, else RGB
    has_cutout: bool
    suggestion: Suggestion


def open_image(data: bytes) -> Image.Image:
    """Validate and decode an upload. Raises :class:`InvalidImageError`."""
    if not data:
        raise InvalidImageError("The file is empty.")
    if len(data) > MAX_UPLOAD_BYTES:
        raise InvalidImageError("Image is too large (max 8 MB).")
    try:
        probe = Image.open(io.BytesIO(data))
        fmt = probe.format
        probe.verify()
    except (UnidentifiedImageError, OSError, Image.DecompressionBombError, SyntaxError):
        raise InvalidImageError("That file doesn't look like a valid image.") from None
    if fmt not in ALLOWED_FORMATS:
        raise InvalidImageError("Please upload a JPEG, PNG or WebP photo.")
    try:
        img = Image.open(io.BytesIO(data))
        img = ImageOps.exif_transpose(img)
        if img.mode in ("RGBA", "LA", "P"):
            rgba = img.convert("RGBA")
            bg = Image.new("RGB", rgba.size, (255, 255, 255))
            bg.paste(rgba, mask=rgba.split()[3])
            img = bg
        else:
            img = img.convert("RGB")
    except (OSError, Image.DecompressionBombError):
        raise InvalidImageError("That image couldn't be read.") from None
    img.thumbnail((FULL_EDGE, FULL_EDGE), Image.LANCZOS)
    if min(img.size) < 48:
        raise InvalidImageError("Image is too small.")
    return img


# --------------------------------------------------------------------------- #
# Background tidy-up
# --------------------------------------------------------------------------- #

def _border_pixels(arr: np.ndarray) -> np.ndarray:
    return np.concatenate([arr[0], arr[-1], arr[:, 0], arr[:, -1]], axis=0)


def _plausible(mask: np.ndarray) -> bool:
    """A real cut holds a solid garment near the middle of the frame.

    When the backdrop leaks into the garment (pale cloth on a pale wall) the mask
    comes out in pieces, so the middle of the frame is mostly *not* garment.
    """
    h, w = mask.shape
    centre = mask[int(h * 0.4): int(h * 0.6), int(w * 0.4): int(w * 0.6)]
    return bool(centre.size) and float(centre.mean()) >= 0.8


def remove_background(img: Image.Image) -> Image.Image | None:
    """Return an RGBA cutout, or ``None`` if the background isn't simple enough.

    Conservative on purpose: works for garments photographed against a fairly
    uniform surface (wall, bedsheet, floor). When the border isn't uniform, or
    the result looks implausible, we keep the original photo instead of
    producing a bad cut.
    """
    work = img.copy()
    work.thumbnail((420, 420), Image.BILINEAR)
    arr = np.asarray(work, dtype=np.int16)
    border = _border_pixels(arr)
    bg = np.median(border, axis=0)
    spread = np.abs(border - bg).sum(axis=1)
    if np.mean(spread < 60) < 0.8:  # border isn't mostly one colour
        return None

    dist = np.abs(arr - bg).sum(axis=2)
    h, w = dist.shape
    seeds = [(x, 0) for x in range(0, w, 12)] + [(x, h - 1) for x in range(0, w, 12)]
    seeds += [(0, y) for y in range(0, h, 12)] + [(w - 1, y) for y in range(0, h, 12)]

    mask = None
    # Loose pass first (tolerates shadows and creases); a tighter pass rescues pale
    # garments that sit close to the backdrop colour.
    for tolerance in (70, 38):
        # .copy() detaches from the numpy buffer; floodfill silently no-ops on it otherwise.
        similar = Image.fromarray(np.where(dist < tolerance, 255, 0).astype(np.uint8), "L").copy()
        for seed in seeds:
            if similar.getpixel(seed) == 255:
                ImageDraw.floodfill(similar, seed, 128)
        candidate = np.asarray(similar) != 128  # True = garment
        if 0.06 < float(candidate.mean()) < 0.9 and _plausible(candidate):
            mask = candidate
            break
    if mask is None:
        return None

    mask_img = Image.fromarray((mask * 255).astype(np.uint8), "L")
    mask_img = mask_img.filter(ImageFilter.MedianFilter(5))
    mask_img = mask_img.resize(img.size, Image.BILINEAR).filter(ImageFilter.GaussianBlur(1.2))
    # Slightly sharpen the matte so edges don't look hazy.
    mask_img = mask_img.point(lambda v: 0 if v < 70 else (255 if v > 185 else int((v - 70) * 255 / 115)))

    rgba = img.convert("RGBA")
    rgba.putalpha(mask_img)
    box = mask_img.getbbox()
    if box is None:
        return None
    pad = int(max(img.size) * 0.02)
    box = (max(box[0] - pad, 0), max(box[1] - pad, 0),
           min(box[2] + pad, img.size[0]), min(box[3] + pad, img.size[1]))
    return rgba.crop(box)


# --------------------------------------------------------------------------- #
# Colour + pattern + category suggestions
# --------------------------------------------------------------------------- #

def _garment_pixels(img: Image.Image) -> np.ndarray:
    small = img.copy()
    small.thumbnail((140, 140), Image.BILINEAR)
    if small.mode == "RGBA":
        arr = np.asarray(small)
        px = arr[arr[:, :, 3] > 200][:, :3]
        if len(px) >= 200:
            return px.astype(np.float32)
        small = small.convert("RGB")
    arr = np.asarray(small.convert("RGB"))
    h, w, _ = arr.shape
    centre = arr[int(h * 0.2): int(h * 0.8), int(w * 0.2): int(w * 0.8)]
    return centre.reshape(-1, 3).astype(np.float32)


def dominant_colors(img: Image.Image, k: int = 4) -> list[tuple[tuple[int, int, int], float]]:
    """Small k-means over garment pixels. Returns [(rgb, share)] largest first."""
    px = _garment_pixels(img)
    if len(px) > 6000:
        px = px[np.random.default_rng(7).choice(len(px), 6000, replace=False)]
    k = min(k, len(np.unique(px.astype(np.int32), axis=0)))
    if k <= 1:
        return [((int(px[:, 0].mean()), int(px[:, 1].mean()), int(px[:, 2].mean())), 1.0)]
    rng = np.random.default_rng(3)
    centres = px[rng.choice(len(px), k, replace=False)]
    for _ in range(12):
        d = ((px[:, None, :] - centres[None, :, :]) ** 2).sum(axis=2)
        labels = d.argmin(axis=1)
        for i in range(k):
            members = px[labels == i]
            if len(members):
                centres[i] = members.mean(axis=0)
    counts = np.bincount(labels, minlength=k) / len(px)
    order = np.argsort(-counts)
    return [(tuple(int(c) for c in centres[i]), float(counts[i])) for i in order]


def _guess_pattern(img: Image.Image) -> str:
    """Solid vs printed from texture energy inside the garment (a rough hint)."""
    small = img.copy()
    small.thumbnail((160, 160), Image.BILINEAR)
    gray = np.asarray(small.convert("L"), dtype=np.float32)
    if small.mode == "RGBA":
        alpha = np.asarray(small.split()[3]) > 200
        inner = np.asarray(Image.fromarray((alpha * 255).astype(np.uint8)).filter(ImageFilter.MinFilter(7))) > 0
    else:
        inner = np.zeros_like(gray, dtype=bool)
        h, w = gray.shape
        inner[int(h * 0.25): int(h * 0.75), int(w * 0.25): int(w * 0.75)] = True
    gx = np.abs(np.diff(gray, axis=1))[:-1, :]
    gy = np.abs(np.diff(gray, axis=0))[:, :-1]
    energy = (gx + gy)[inner[:-1, :-1]]
    if energy.size < 100:
        return "solid"
    strong = float((energy > 28).mean())
    return "printed" if strong > 0.16 else "solid"


def _clean_stem(filename: str | None) -> str:
    if not filename:
        return ""
    stem = os.path.splitext(os.path.basename(filename))[0]
    return re.sub(r"[_\-\.]+", " ", stem).strip()


def guess_category(filename: str | None, shape: tuple[int, int] | None) -> tuple[str | None, str]:
    stem = _clean_stem(filename).lower()
    if stem:
        for category, words in CATEGORY_KEYWORDS.items():
            if any(w in stem for w in words):
                return category, "high"
    if shape:
        w, h = shape
        ratio = h / max(w, 1)
        if ratio > 1.7:
            return "dress", "low"
        if ratio < 0.7:
            return "shoes", "low"
    return None, "none"


def analyse(img: Image.Image, filename: str | None = None, *, tidy_background: bool = True) -> ProcessedImage:
    cutout = remove_background(img) if tidy_background else None
    final = cutout if cutout is not None else img

    colors = dominant_colors(final)
    primary_rgb = colors[0][0]
    secondary = None
    for rgb, share in colors[1:]:
        dist = sum(abs(a - b) for a, b in zip(rgb, primary_rgb))
        if share >= 0.14 and dist > 90 and name_color(rgb) != name_color(primary_rgb):
            secondary = rgb
            break

    category, confidence = guess_category(filename, final.size)
    sug = Suggestion(
        category=category,
        category_confidence=confidence,
        primary_hex=rgb_to_hex(primary_rgb),
        primary_color=name_color(primary_rgb),
        secondary_hex=rgb_to_hex(secondary) if secondary else None,
        secondary_color=name_color(secondary) if secondary else None,
        pattern=_guess_pattern(final),
        has_cutout=cutout is not None,
    )
    stem = _clean_stem(filename)
    generic = re.fullmatch(r"(img|image|photo|dsc|pxl|whatsapp|screenshot)?[\s\d]*", stem.lower()) is not None
    if stem and not generic:
        sug.name = stem[:1].upper() + stem[1:]
    else:
        noun = {"top": "top", "bottom": "bottoms", "dress": "dress", "outerwear": "layer",
                "shoes": "shoes", "accessory": "accessory"}.get(category or "", "piece")
        sug.name = f"{sug.primary_color.capitalize()} {noun}"
    if cutout is None and tidy_background:
        sug.notes.append("Background left as-is (it wasn't plain enough to tidy automatically).")
    return ProcessedImage(image=final, has_cutout=cutout is not None, suggestion=sug)


# --------------------------------------------------------------------------- #
# Encoding
# --------------------------------------------------------------------------- #

def encode(img: Image.Image, max_edge: int) -> tuple[bytes, str]:
    out = img.copy()
    out.thumbnail((max_edge, max_edge), Image.LANCZOS)
    buf = io.BytesIO()
    out.save(buf, "WEBP", quality=86, method=4)
    return buf.getvalue(), "image/webp"


def decode(data: bytes) -> Image.Image:
    img = Image.open(io.BytesIO(data))
    img.load()
    return img.convert("RGBA")
