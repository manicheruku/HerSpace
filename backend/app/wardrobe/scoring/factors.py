"""The individual scoring factors. Each returns a value in [0, 1] plus the facts behind it.

The ``detail`` dict is what the explanation text is built from, so a sentence can
only ever mention something that was actually measured.
"""

from __future__ import annotations

from app.wardrobe.color import harmony
from app.wardrobe.scoring.config import calibrate_visual
from app.wardrobe.scoring.model import Context, FactorResult, ItemView
from app.wardrobe.vision.types import VisionUnavailable
from app.wardrobe.vocab import STYLE_AFFINITY


# ------------------------------------------------------------------- colour
def color_harmony(a: ItemView, b: ItemView) -> FactorResult:
    """Colour-theory score over the full palettes (share-weighted), not just one colour."""
    total = weight = 0.0
    for ca in a.palette[:3]:
        for cb in b.palette[:3]:
            w = ca.share * cb.share
            score, _ = harmony(ca.info, cb.info)
            total += w * score
            weight += w
    value = total / weight if weight else 0.7
    _, relation = harmony(a.primary, b.primary)
    return FactorResult(
        "color",
        value,
        {
            "a_color": a.primary.name, "b_color": b.primary.name, "relation": relation,
            "a_neutral": a.primary.neutral, "b_neutral": b.primary.neutral,
            "a_palette": [c.info.name for c in a.palette[:3]],
            "b_palette": [c.info.name for c in b.palette[:3]],
        },
    )


# -------------------------------------------------------------------- style
def _affinity(sa: str, sb: str) -> float:
    return 1.0 if sa == sb else STYLE_AFFINITY.get(frozenset({sa, sb}), 0.5)


def style_compat(a: ItemView, b: ItemView) -> FactorResult:
    """Expected style affinity under each piece's style distribution."""
    if not a.style_probs or not b.style_probs:
        return FactorResult("style", None, {"reason": "no style information"})
    value = sum(pa * pb * _affinity(sa, sb) for sa, pa in a.style_probs.items() for sb, pb in b.style_probs.items())
    ta = max(a.style_probs, key=a.style_probs.get)  # type: ignore[arg-type]
    tb = max(b.style_probs, key=b.style_probs.get)  # type: ignore[arg-type]
    return FactorResult(
        "style", min(1.0, value),
        {
            "a_style": ta, "a_conf": a.style_probs[ta], "a_confirmed": a.style_confirmed,
            "b_style": tb, "b_conf": b.style_probs[tb], "b_confirmed": b.style_confirmed,
            "shared": ta == tb,
        },
    )


# ------------------------------------------------------------------ pattern
def _pattern_weight(item: ItemView) -> tuple[float, str]:
    """How strongly patterned the piece is (0 = plain) and the pattern name."""
    if item.pattern_probs and not item.pattern_confirmed:
        p_solid = item.pattern_probs.get("solid", 0.0)
        p_tex = item.pattern_probs.get("textured", 0.0)
        strength = (1.0 - p_solid) - 0.5 * p_tex
        top = max(item.pattern_probs, key=item.pattern_probs.get)  # type: ignore[arg-type]
        return max(0.0, strength), top
    if item.pattern == "solid":
        return 0.0, "solid"
    if item.pattern == "textured":
        return 0.3, "textured"
    return 1.0, item.pattern


def pattern_compat(a: ItemView, b: ItemView) -> FactorResult:
    pa, na = _pattern_weight(a)
    pb, nb = _pattern_weight(b)
    value = 1.0 - 0.75 * pa * pb
    return FactorResult(
        "pattern", value,
        {"a_pattern": na, "b_pattern": nb, "a_strength": pa, "b_strength": pb, "clash": pa * pb > 0.5},
    )


# ----------------------------------------------------------------- occasion
def occasion_compat(a: ItemView, b: ItemView, ctx: Context) -> FactorResult:
    if not a.occasion_probs or not b.occasion_probs:
        return FactorResult("occasion", None, {"reason": "no occasion information"})
    if ctx.occasion:
        def fit(item: ItemView) -> float:
            best = max(item.occasion_probs.values())
            return item.occasion_probs.get(ctx.occasion, 0.0) / best if best else 0.0

        fa, fb = fit(a), fit(b)
        return FactorResult(
            "occasion", (fa * fb) ** 0.5,
            {"requested": ctx.occasion, "a_fit": fa, "b_fit": fb},
        )
    keys = set(a.occasion_probs) | set(b.occasion_probs)
    overlap = sum(min(a.occasion_probs.get(k, 0.0), b.occasion_probs.get(k, 0.0)) for k in keys)
    from app.wardrobe.vocab import OCCASIONS

    mins = {k: min(a.occasion_probs.get(k, 0.0), b.occasion_probs.get(k, 0.0)) for k in keys}
    shared_list = [k for k in sorted(mins, key=lambda k: (-round(mins[k], 3), OCCASIONS.index(k) if k in OCCASIONS else 99))
                   if mins[k] >= 0.15][:3]
    return FactorResult(
        "occasion", min(1.0, overlap),
        {"shared": shared_list[0] if shared_list else "", "shared_list": shared_list, "overlap": overlap,
         "a_confirmed": a.occasion_confirmed, "b_confirmed": b.occasion_confirmed},
    )


# ------------------------------------------------------------------- visual
def visual_factor(raw: float | None, model: str | None) -> FactorResult:
    """Image-model coordination of the composite outfit (None = model unavailable)."""
    if raw is None:
        return FactorResult("visual", None, {"reason": "image model unavailable"})
    return FactorResult("visual", calibrate_visual(raw), {"raw": raw, "model": model})


# ------------------------------------------------------------- composition
def pair_factors(a: ItemView, b: ItemView, ctx: Context) -> dict[str, FactorResult]:
    """Everything except the (expensive) visual factor."""
    return {
        "color": color_harmony(a, b),
        "style": style_compat(a, b),
        "pattern": pattern_compat(a, b),
        "occasion": occasion_compat(a, b, ctx),
    }


__all__ = [
    "color_harmony", "style_compat", "pattern_compat", "occasion_compat",
    "visual_factor", "pair_factors", "VisionUnavailable",
]
