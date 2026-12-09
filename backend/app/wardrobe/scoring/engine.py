"""Combine factors into a 0-100 compatibility score, plus bounded personal adjustments.

    base       = 100 * sum(weight_f * value_f) over the factors that could be computed
                 (weights renormalised over those factors)
    adjustments= preference (+/-), season & weather (+/-), repetition (-)
    score      = clamp(base + adjustments, 0, 100)

Every number that goes into the score is returned, so the UI and the explanation
can show exactly where it came from.
"""

from __future__ import annotations

from app.wardrobe.color import harmony
from app.wardrobe.scoring import factors as F
from app.wardrobe.scoring.config import ScoringConfig
from app.wardrobe.scoring.model import (
    CORE,
    Adjustment,
    Context,
    FactorResult,
    ItemView,
    ScoredOutfit,
    signature,
)


def _single_piece_factors(item: ItemView, ctx: Context) -> dict[str, FactorResult]:
    """A dress on its own has no partner to compare with, so only intrinsic checks apply."""
    pal = item.palette[:3]
    if len(pal) < 2:
        color = FactorResult("color", 0.85, {"single_piece": True, "a_color": item.primary.name, "relation": "single-colour"})
    else:
        total = weight = 0.0
        for i, ca in enumerate(pal):
            for cb in pal[i + 1:]:
                w = ca.share * cb.share
                total += w * harmony(ca.info, cb.info)[0]
                weight += w
        color = FactorResult("color", total / weight if weight else 0.85,
                             {"single_piece": True, "a_color": pal[0].info.name, "b_color": pal[1].info.name,
                              "relation": harmony(pal[0].info, pal[1].info)[1]})
    out = {"color": color, "pattern": FactorResult("pattern", 1.0, {"single_piece": True, "a_pattern": item.pattern, "clash": False})}
    if ctx.occasion and item.occasion_probs:
        best = max(item.occasion_probs.values())
        fit = item.occasion_probs.get(ctx.occasion, 0.0) / best if best else 0.0
        out["occasion"] = FactorResult("occasion", fit, {"requested": ctx.occasion, "a_fit": fit, "single_piece": True})
    return out


def adjustments(items: list[ItemView], extras: list[ItemView], ctx: Context, cfg: ScoringConfig) -> list[Adjustment]:
    out: list[Adjustment] = []
    all_items = items + extras
    sig = signature(i.id for i in items)  # history/favourites are keyed by the core pieces

    # -- preferences (personal taste)
    pref = 0.0
    why: list[str] = []
    if ctx.pref_styles:
        mass = sum(sum(p for s, p in i.style_probs.items() if s in ctx.pref_styles) for i in items if i.style_probs)
        n = max(1, sum(1 for i in items if i.style_probs))
        share = mass / n
        if share > 0.3:
            pref += share
            why.append("matches the styles you like")
    if ctx.fav_colors and any(i.primary.name in ctx.fav_colors for i in all_items):
        pref += 0.5
        why.append("includes a colour you love")
    if ctx.avoided_colors and any(i.primary.name in ctx.avoided_colors for i in all_items):
        pref -= 1.0
        why.append("includes a colour you avoid")
    if sig in ctx.favorite_signatures:
        pref += 1.0
        why.append("is one of your favourites")
    if pref:
        pref = max(-1.0, min(1.0, pref))
        out.append(Adjustment("preference", round(pref * cfg.preference_points, 1), "; ".join(why)))

    # -- season & weather
    ctxp = 0.0
    ctx_why: list[str] = []
    off_season = [i for i in items if i.seasons and ctx.season not in i.seasons]
    if off_season:
        ctxp -= 0.6 * len(off_season) / len(items)
        ctx_why.append(f"{off_season[0].name} isn't marked for {ctx.season}")
    has_outer = any(i.category == "outerwear" for i in extras)
    if ctx.temp_c is not None:
        if ctx.temp_c <= 14 and has_outer:
            ctxp += 0.6
            ctx_why.append(f"layer for the {round(ctx.temp_c)}°C air")
        elif ctx.temp_c <= 14:
            ctxp -= 0.4
            ctx_why.append(f"no layer for {round(ctx.temp_c)}°C")
        elif ctx.temp_c >= 29 and has_outer:
            ctxp -= 0.6
            ctx_why.append(f"a layer at {round(ctx.temp_c)}°C")
    if ctxp:
        ctxp = max(-1.0, min(1.0, ctxp))
        out.append(Adjustment("conditions", round(ctxp * cfg.context_points, 1), "; ".join(ctx_why)))

    # -- repetition & wear history
    worn_sig = ctx.worn_signatures.get(sig)
    sig_recency = 0.0
    if worn_sig is not None:
        sig_recency = max(0.0, 1.0 - (ctx.today - worn_sig).days / 14)
    item_recency = 0.0
    recent_item = None
    for i in items:
        if i.last_worn_on is not None:
            r = max(0.0, 1.0 - (ctx.today - i.last_worn_on).days / 14)
            if r > item_recency:
                item_recency, recent_item = r, i
    penalty = max(sig_recency, 0.5 * item_recency)
    if penalty > 0:
        if sig_recency >= 0.5 * item_recency and worn_sig is not None:
            reason = f"you wore this exact outfit {(ctx.today - worn_sig).days} day(s) ago"
        else:
            reason = f"you wore {recent_item.name.lower()} {(ctx.today - recent_item.last_worn_on).days} day(s) ago"
        out.append(Adjustment("repetition", -round(penalty * cfg.repetition_points, 1), reason))
    return out


def score_core(
    core: list[ItemView],
    extras: list[ItemView],
    ctx: Context,
    cfg: ScoringConfig,
    *,
    visual_raw: float | None,
    visual_model: str | None = None,
) -> ScoredOutfit:
    if len(core) == 2:
        fs = F.pair_factors(core[0], core[1], ctx)
    elif len(core) == 1:
        fs = _single_piece_factors(core[0], ctx)
    else:
        raise ValueError("A core outfit is one dress or a top and a bottom.")
    fs["visual"] = F.visual_factor(visual_raw, visual_model)

    results = [fs[k] for k in ("color", "visual", "style", "pattern", "occasion") if k in fs]
    available = {r.name for r in results if r.available}
    weights = cfg.normalised(available)
    contributions = {r.name: 100.0 * weights.get(r.name, 0.0) * r.value for r in results if r.available}  # type: ignore[operator]
    base = sum(contributions.values())
    adj = adjustments(core, extras, ctx, cfg)
    score = max(0.0, min(100.0, base + sum(a.points for a in adj)))
    return ScoredOutfit(
        item_ids=tuple(sorted(i.id for i in core + extras)),
        score=round(score, 1),
        base_score=round(base, 1),
        factors=results,
        weights=weights,
        contributions={k: round(v, 1) for k, v in contributions.items()},
        adjustments=adj,
        core_ids=tuple(sorted(i.id for i in core)),
        extras=tuple(sorted(i.id for i in extras)),
    )


def is_core(item: ItemView) -> bool:
    return item.category in CORE
