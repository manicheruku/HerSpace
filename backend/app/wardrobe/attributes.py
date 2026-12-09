"""Turn raw model distributions into reviewable garment attributes.

Nothing is invented here: every value is the model's top choice, carried with its
probability, and anything the model isn't sure about is flagged ``needs_review`` so
the UI asks the user instead of silently guessing.
"""

from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np

from app.wardrobe.color import name_color, rgb_to_hex
from app.wardrobe.vision.types import Distribution, GarmentAI

# Review thresholds (probability of the winning label / lead over the runner-up).
CATEGORY_MIN_PROB = 0.60
CATEGORY_MIN_MARGIN = 0.25
PATTERN_MIN_PROB = 0.55
MULTI_LABEL_MIN_PROB = 0.25  # style/occasion/season tags below this aren't proposed


@dataclass
class Field_:
    value: str | None
    confidence: float
    needs_review: bool
    alternatives: list[tuple[str, float]] = field(default_factory=list)


@dataclass
class Suggestion:
    """Everything proposed for the review screen."""

    ai_used: bool
    category: Field_
    garment_type: Field_
    pattern: Field_
    styles: list[tuple[str, float]]
    occasions: list[tuple[str, float]]
    seasons: list[tuple[str, float]]
    palette: list[dict]
    name: str
    model: str | None
    needs_review: bool
    reasons: list[str]


def palette_from_clusters(clusters: list[tuple[tuple[int, int, int], float]], max_colors: int = 4) -> list[dict]:
    """Merge clusters that share a colour name; keep the biggest few."""
    merged: dict[str, dict] = {}
    for rgb, share in clusters:
        name = name_color(rgb)
        if name in merged:
            merged[name]["share"] += share
        else:
            merged[name] = {"hex": rgb_to_hex(rgb), "name": name, "share": share}
    ordered = sorted(merged.values(), key=lambda c: c["share"], reverse=True)
    total = sum(c["share"] for c in ordered) or 1.0
    out = [{**c, "share": round(c["share"] / total, 3)} for c in ordered if c["share"] / total >= 0.06]
    return out[:max_colors]


def _pick(dist: Distribution, min_prob: float, min_margin: float = 0.0) -> Field_:
    label, prob = dist.top
    margin = dist.margin
    return Field_(
        value=label,
        confidence=round(prob, 3),
        needs_review=prob < min_prob or margin < min_margin,
        alternatives=[(l, round(p, 3)) for l, p in dist.top_k(3)[1:]],
    )


def suggest(ai: GarmentAI | None, palette: list[dict], *, forced_category: str | None = None) -> Suggestion:
    """Build the proposed attributes from model output (or flag everything if no model)."""
    primary = palette[0] if palette else {"name": "grey", "hex": "#999999"}
    if ai is None:
        return Suggestion(
            ai_used=False,
            category=Field_(forced_category, 0.0, True),
            garment_type=Field_(None, 0.0, True),
            pattern=Field_(None, 0.0, True),
            styles=[], occasions=[], seasons=[],
            palette=palette,
            name=f"{primary['name'].capitalize()} piece",
            model=None,
            needs_review=True,
            reasons=["The AI model isn't available, so only colours were read. Please fill in the rest."],
        )

    reasons: list[str] = []
    category = _pick(ai.category, CATEGORY_MIN_PROB, CATEGORY_MIN_MARGIN)
    if forced_category:
        # Segmentation already told us where on the body the garment sits; the image
        # model is used as a cross-check rather than the sole authority.
        agree = ai.category.probs.get(forced_category, 0.0)
        category = Field_(forced_category, round(agree, 3), agree < 0.4, [(l, round(p, 3)) for l, p in ai.category.top_k(3)])
        if agree < 0.4:
            reasons.append(
                f"Segmentation says this is a {forced_category}, but the image model reads it as "
                f"{ai.category.top[0]} ({ai.category.top[1]:.0%}). Please check."
            )
    elif category.needs_review:
        reasons.append(f"Not sure about the category ({category.value} {category.confidence:.0%}).")

    # Fine-grained type only as a hint within the category.
    gtype = _pick(ai.garment_type, 0.4)
    pattern = _pick(ai.pattern, PATTERN_MIN_PROB)
    if pattern.needs_review:
        reasons.append(f"Pattern is unclear ({pattern.value} {pattern.confidence:.0%}).")

    styles = ai.style.top_k(2, MULTI_LABEL_MIN_PROB)
    occasions = ai.occasion.top_k(2, MULTI_LABEL_MIN_PROB)
    seasons = ai.season.top_k(2, 0.30)

    type_word = gtype.value if gtype.value and not gtype.needs_review else {
        "top": "top", "bottom": "bottoms", "dress": "dress", "outerwear": "layer",
        "shoes": "shoes", "accessory": "accessory",
    }.get(category.value or "", "piece")
    if gtype.value and category.value:
        # Don't name a "jeans" when the category came out as top.
        from app.wardrobe.vision.prompts import GARMENT_TYPES

        if GARMENT_TYPES.get(gtype.value, ("",))[0] != category.value:
            type_word = {"top": "top", "bottom": "bottoms", "dress": "dress", "outerwear": "layer",
                         "shoes": "shoes", "accessory": "accessory"}.get(category.value, "piece")

    return Suggestion(
        ai_used=True,
        category=category,
        garment_type=gtype,
        pattern=pattern,
        styles=[(l, round(p, 3)) for l, p in styles],
        occasions=[(l, round(p, 3)) for l, p in occasions],
        seasons=[(l, round(p, 3)) for l, p in seasons],
        palette=palette,
        name=f"{primary['name'].capitalize()} {type_word}",
        model=ai.model,
        needs_review=category.needs_review or pattern.needs_review,
        reasons=reasons,
    )


# ---------------------------------------------------------------- persistence
def to_storage(ai: GarmentAI | None, sug: Suggestion) -> dict | None:
    """The JSON stored in ``wardrobe_items.ai_attributes``."""
    if ai is None:
        return {"ai_used": False, "palette": sug.palette}
    return {
        "ai_used": True,
        "model": ai.model,
        "category": {k: round(v, 4) for k, v in ai.category.probs.items()},
        "garment_type": {k: round(v, 4) for k, v in ai.garment_type.top_k(5)},
        "pattern": {k: round(v, 4) for k, v in ai.pattern.probs.items()},
        "style": {k: round(v, 4) for k, v in ai.style.probs.items()},
        "occasion": {k: round(v, 4) for k, v in ai.occasion.probs.items()},
        "season": {k: round(v, 4) for k, v in ai.season.probs.items()},
        "palette": sug.palette,
        "confidence": {
            "category": sug.category.confidence,
            "pattern": sug.pattern.confidence,
        },
    }


def embedding_to_bytes(emb: np.ndarray) -> bytes:
    return np.asarray(emb, dtype=np.float16).tobytes()


def embedding_from_bytes(raw: bytes | None) -> np.ndarray | None:
    if not raw:
        return None
    v = np.frombuffer(raw, dtype=np.float16).astype(np.float32)
    n = np.linalg.norm(v)
    return v / n if n else v
