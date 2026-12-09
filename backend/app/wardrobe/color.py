"""Colour naming and colour-theory harmony scoring (pure Python, no ML)."""

from __future__ import annotations

import colorsys
from dataclasses import dataclass

RGB = tuple[int, int, int]

# Colour names that go with nearly everything.
NEUTRAL_NAMES = frozenset(
    {"black", "white", "cream", "beige", "grey", "light grey", "charcoal", "tan", "camel",
     "navy", "denim", "brown", "ivory"}
)
DARK_NEUTRALS = frozenset({"black", "navy", "charcoal"})


@dataclass(frozen=True)
class ColorInfo:
    hex: str
    name: str
    h: float  # 0-360
    s: float  # 0-1
    l: float  # 0-1

    @property
    def neutral(self) -> bool:
        return self.name in NEUTRAL_NAMES


def hex_to_rgb(value: str) -> RGB:
    value = value.lstrip("#")
    return int(value[0:2], 16), int(value[2:4], 16), int(value[4:6], 16)


def rgb_to_hex(rgb: RGB) -> str:
    r, g, b = (max(0, min(255, int(round(c)))) for c in rgb)
    return f"#{r:02x}{g:02x}{b:02x}"


def rgb_to_hsl(rgb: RGB) -> tuple[float, float, float]:
    r, g, b = (c / 255 for c in rgb)
    h, l, s = colorsys.rgb_to_hls(r, g, b)
    return h * 360, s, l


def name_color(rgb: RGB) -> str:
    """Return a friendly colour name for an RGB value using HSL bands."""
    h, s, l = rgb_to_hsl(rgb)

    if l < 0.13:
        return "black"
    if l > 0.95 and s < 0.35:
        return "white"
    if s < 0.10:
        if l > 0.80:
            return "light grey"
        if l < 0.28:
            return "charcoal"
        return "grey"

    # Warm neutrals
    if 18 <= h < 52 and s < 0.65:
        if l > 0.86:
            return "cream"
        if l > 0.66 and s < 0.62:
            return "beige"
        if l > 0.45:
            return "camel" if s > 0.35 else "tan"
        if l <= 0.45 and s > 0.18:
            return "brown"
    if 8 <= h < 18 and l < 0.40 and s > 0.2:
        return "brown"

    # Blues: navy / denim first
    if 195 <= h < 255:
        if l < 0.24:
            return "navy"
        if 0.24 <= l < 0.52 and s < 0.62:
            return "denim"
        if l > 0.75:
            return "sky blue"
        return "blue"

    if h < 8 or h >= 352:
        if l < 0.34:
            return "burgundy"
        if l > 0.80:
            return "blush"
        return "red"
    if 330 <= h < 352:
        if l < 0.42:
            return "burgundy"
        if l > 0.78:
            return "blush"
        return "pink"
    if 8 <= h < 40:
        if l > 0.78:
            return "peach"
        return "rust" if l < 0.45 else "orange"
    if 40 <= h < 68:
        if l < 0.55:
            return "mustard"
        return "pale yellow" if l > 0.8 else "yellow"
    if 68 <= h < 165:
        if s < 0.30:
            return "sage"
        if h < 95 and l < 0.45:
            return "olive"
        if l > 0.82:
            return "mint"
        return "green"
    if 165 <= h < 195:
        return "teal"
    if 255 <= h < 300:
        return "lavender" if l > 0.72 else "purple"
    return "magenta" if l < 0.7 else "pink"


def describe(hex_value: str) -> ColorInfo:
    rgb = hex_to_rgb(hex_value)
    h, s, l = rgb_to_hsl(rgb)
    return ColorInfo(hex=hex_value.lower(), name=name_color(rgb), h=h, s=s, l=l)


def _hue_distance(a: float, b: float) -> float:
    d = abs(a - b) % 360
    return min(d, 360 - d)


def harmony(a: ColorInfo, b: ColorInfo) -> tuple[float, str]:
    """Score how well two colours sit together (0-1) with a relation label."""
    if a.name == b.name:
        # Same colour name: tonal dressing works for neutrals, bolder otherwise.
        return (0.8, "tonal") if a.neutral else (0.72, "tonal")

    if a.neutral and b.neutral:
        if a.name in DARK_NEUTRALS and b.name in DARK_NEUTRALS:
            return 0.6, "dark-neutrals"
        if {a.name, b.name} & {"black", "white"}:
            return 0.95, "classic-neutrals"
        return 0.88, "neutrals"

    if a.neutral or b.neutral:
        neutral, color = (a, b) if a.neutral else (b, a)
        if neutral.name in ("black", "white", "cream", "ivory", "grey", "light grey", "charcoal"):
            return 0.92, "neutral-with-colour"
        if neutral.name in ("beige", "tan", "camel", "brown"):
            # Earthy neutrals love blues, greens, creams, and soft pastels; fight with hot pinks.
            if color.name in ("pink", "magenta", "red") and color.s > 0.6:
                return 0.62, "neutral-with-colour"
            return 0.88, "neutral-with-colour"
        if neutral.name in ("navy", "denim"):
            if color.name in ("purple", "green", "teal") and color.s > 0.55:
                return 0.65, "neutral-with-colour"
            return 0.88, "neutral-with-colour"
        return 0.85, "neutral-with-colour"

    d = _hue_distance(a.h, b.h)
    both_loud = a.s > 0.62 and b.s > 0.62
    both_soft = a.s < 0.45 and b.s < 0.45
    if d < 22:
        score, rel = (0.88, "tonal") if abs(a.l - b.l) > 0.12 else (0.76, "tonal")
    elif d < 55:
        score, rel = 0.82, "analogous"
    elif d < 100:
        score, rel = (0.7 if both_soft else 0.5), "contrast"
    elif d < 150:
        score, rel = (0.7 if both_soft else 0.55), "triad"
    else:
        score, rel = (0.84 if both_soft else 0.7), "complementary"
    if both_loud and rel not in ("tonal", "analogous"):
        score -= 0.2
    return max(score, 0.0), rel
