"""Rank every valid combination in the wardrobe.

Two stages keep the expensive image model off the hot path:

1. every top x bottom (and every dress) gets the cheap factors (colour, style,
   pattern, occasion) plus adjustments;
2. only the best ``shortlist`` candidates are sent to the image model for the visual
   coordination factor, and those results are cached in the database.
"""

from __future__ import annotations

from dataclasses import dataclass
from itertools import product
from typing import Protocol

from app.wardrobe.color import harmony
from app.wardrobe.scoring.config import ScoringConfig
from app.wardrobe.scoring.engine import score_core
from app.wardrobe.scoring.model import CORE, Context, ItemView, ScoredOutfit, signature

MIN_SCORE = 35.0
REUSE_PENALTY = 2.0  # selection-order nudge only; displayed scores are never altered


class VisualProvider(Protocol):
    model: str | None

    def scores(self, cores: list[tuple[ItemView, ...]]) -> list[float | None]:
        """Raw coordination probability per core group (None if unavailable)."""
        ...


class NoVisual:
    model = None

    def scores(self, cores):
        return [None] * len(cores)


@dataclass
class RankingStats:
    considered: int = 0
    shortlisted: int = 0
    visual_used: bool = False


def _passes_occasion(item: ItemView, ctx: Context) -> bool:
    """Only the user's own explicit tags can exclude a piece outright; model guesses never do."""
    if not ctx.occasion or item.category not in CORE or not item.occasion_confirmed:
        return True
    return ctx.occasion in item.occasion_probs


def wants_outerwear(ctx: Context) -> bool:
    if ctx.temp_c is not None:
        return ctx.temp_c <= 20
    return ctx.season in ("winter", "autumn")


def _mean_harmony(core: tuple[ItemView, ...], extra: ItemView) -> float:
    return sum(harmony(extra.primary, c.primary)[0] for c in core) / len(core)


def choose_extras(core: tuple[ItemView, ...], by_cat: dict[str, list[ItemView]], ctx: Context) -> list[ItemView]:
    """Add finishing pieces only when they genuinely suit the core (never by default)."""
    extras: list[ItemView] = []
    for category, threshold in (("shoes", 0.78), ("outerwear", 0.72), ("accessory", 0.85)):
        pool = by_cat.get(category, [])
        if not pool or (category == "outerwear" and not wants_outerwear(ctx)):
            continue
        best = max(pool, key=lambda e: _mean_harmony(core, e))
        if _mean_harmony(core, best) >= threshold:
            extras.append(best)
    return extras


def generate(
    items: list[ItemView],
    ctx: Context,
    cfg: ScoringConfig,
    visual: VisualProvider | None = None,
    *,
    limit: int = 8,
    shortlist: int | None = None,
) -> tuple[list[ScoredOutfit], RankingStats]:
    visual = visual or NoVisual()
    pool = [i for i in items if i.id not in ctx.excluded_item_ids and _passes_occasion(i, ctx)]
    by_cat: dict[str, list[ItemView]] = {}
    for it in pool:
        by_cat.setdefault(it.category, []).append(it)

    cores: list[tuple[ItemView, ...]] = [(d,) for d in by_cat.get("dress", [])]
    cores += [(t, b) for t, b in product(by_cat.get("top", []), by_cat.get("bottom", []))]
    stats = RankingStats(considered=len(cores))
    if not cores:
        return [], stats

    # Stage 1: cheap factors for every combination.
    cheap = [(score_core(list(c), [], ctx, cfg, visual_raw=None), c) for c in cores]
    cheap = [(s, c) for s, c in cheap if signature(i.id for i in c) not in ctx.blocked_signatures]
    cheap.sort(key=lambda sc: sc[0].score, reverse=True)
    keep = shortlist or max(30, limit * 4)
    top = cheap[:keep]
    stats.shortlisted = len(top)

    # Stage 2: image-model coordination for the shortlist (cached by the provider).
    raws = visual.scores([c for _, c in top])
    stats.visual_used = any(r is not None for r in raws)

    ranked: list[ScoredOutfit] = []
    for (_, core), raw in zip(top, raws):
        extras = choose_extras(core, by_cat, ctx)
        scored = score_core(list(core), extras, ctx, cfg, visual_raw=raw, visual_model=visual.model)
        if scored.score >= MIN_SCORE:
            ranked.append(scored)
    ranked.sort(key=lambda s: s.score, reverse=True)

    # Greedy selection so one favourite piece doesn't fill the whole list.
    chosen: list[ScoredOutfit] = []
    use: dict[int, int] = {}
    pool_left = ranked[:]
    while pool_left and len(chosen) < limit:
        pool_left.sort(key=lambda s: s.score - REUSE_PENALTY * sum(use.get(i, 0) for i in s.core_ids), reverse=True)
        pick = pool_left.pop(0)
        chosen.append(pick)
        for i in pick.core_ids:
            use[i] = use.get(i, 0) + 1
    chosen.sort(key=lambda s: s.score, reverse=True)  # what is shown is always in true score order
    return chosen, stats


def wardrobe_gaps(items: list[ItemView]) -> list[str]:
    count: dict[str, int] = {}
    for it in items:
        count[it.category] = count.get(it.category, 0) + 1
    if count.get("dress") or (count.get("top") and count.get("bottom")):
        return []
    if not items:
        return ["Add a few pieces to your closet and I'll start pairing them."]
    needs = []
    if not count.get("top"):
        needs.append("a top")
    if not count.get("bottom"):
        needs.append("a bottom (or a dress)")
    return [f"To rank outfits I need {' and '.join(needs)}."] if needs else []
