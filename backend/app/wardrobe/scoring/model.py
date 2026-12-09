"""Plain data types for scoring (no ORM, no I/O)."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date

from app.wardrobe.color import ColorInfo, describe

CORE = ("top", "bottom", "dress")


@dataclass(frozen=True)
class PaletteColor:
    info: ColorInfo
    share: float


@dataclass(frozen=True, eq=False)  # identity hash: it holds dicts
class ItemView:
    """A wardrobe item as the scorer sees it: attributes only, no pixels."""

    id: int
    revision: int
    name: str
    category: str
    garment_type: str | None
    palette: tuple[PaletteColor, ...]  # largest first, shares sum to ~1
    pattern: str
    pattern_probs: dict[str, float]  # {} when unknown
    pattern_confirmed: bool
    style_probs: dict[str, float]  # model distribution, or uniform over the user's tags
    style_confirmed: bool
    occasion_probs: dict[str, float]
    occasion_confirmed: bool
    seasons: frozenset[str]
    last_worn_on: date | None
    wear_count: int
    ai_used: bool

    @property
    def primary(self) -> ColorInfo:
        return self.palette[0].info


def _uniform(tags) -> dict[str, float]:
    tags = list(tags or [])
    return {t: 1.0 / len(tags) for t in tags} if tags else {}


def make_item_view(row) -> ItemView:
    """Build a scorer view from a ``WardrobeItem`` row.

    User-confirmed tags always win over model guesses: if she picked styles or
    occasions herself they become the (uniform) distribution; otherwise the saved
    model distribution is used.
    """
    ai = row.ai_attributes or {}
    palette_json = ai.get("palette") or []
    palette: list[PaletteColor] = []
    for c in palette_json:
        palette.append(PaletteColor(describe(c["hex"]), float(c.get("share", 0.0))))
    if not palette:
        palette = [PaletteColor(describe(row.primary_hex), 1.0)]
        if row.secondary_hex:
            palette = [PaletteColor(describe(row.primary_hex), 0.8), PaletteColor(describe(row.secondary_hex), 0.2)]
    # The stored primary colour is authoritative (she may have corrected it).
    if palette[0].info.hex != row.primary_hex.lower():
        rest = [p for p in palette if p.info.hex != row.primary_hex.lower()]
        palette = [PaletteColor(describe(row.primary_hex), max(palette[0].share, 0.5))] + rest

    style_tags = list(row.styles or [])
    occ_tags = list(row.occasions or [])
    return ItemView(
        id=row.id,
        revision=row.revision,
        name=row.name,
        category=row.category,
        garment_type=(next(iter(ai.get("garment_type", {})), None) if ai.get("ai_used") else None),
        palette=tuple(palette),
        pattern=row.pattern,
        pattern_probs=ai.get("pattern", {}) if ai.get("ai_used") else {},
        pattern_confirmed=not ai.get("ai_used") or ai.get("pattern_edited", False),
        style_probs=_uniform(style_tags) or (ai.get("style", {}) if ai.get("ai_used") else {}),
        style_confirmed=bool(style_tags),
        occasion_probs=_uniform(occ_tags) or (ai.get("occasion", {}) if ai.get("ai_used") else {}),
        occasion_confirmed=bool(occ_tags),
        seasons=frozenset(row.seasons or []),
        last_worn_on=row.last_worn_on,
        wear_count=row.wear_count,
        ai_used=bool(ai.get("ai_used")),
    )


@dataclass
class Context:
    today: date
    season: str
    temp_c: float | None = None
    raining: bool = False
    occasion: str | None = None
    excluded_item_ids: set[int] = field(default_factory=set)
    blocked_signatures: set[str] = field(default_factory=set)
    worn_signatures: dict[str, date] = field(default_factory=dict)
    favorite_signatures: set[str] = field(default_factory=set)
    pref_styles: set[str] = field(default_factory=set)
    fav_colors: set[str] = field(default_factory=set)
    avoided_colors: set[str] = field(default_factory=set)


@dataclass
class FactorResult:
    name: str
    value: float | None  # 0-1, None when the factor can't be computed
    detail: dict = field(default_factory=dict)

    @property
    def available(self) -> bool:
        return self.value is not None


@dataclass
class Adjustment:
    name: str
    points: float  # signed, on the 0-100 scale
    reason: str


@dataclass
class ScoredOutfit:
    item_ids: tuple[int, ...]
    score: float  # 0-100
    base_score: float  # weighted factors only, before adjustments
    factors: list[FactorResult]
    weights: dict[str, float]  # normalised weights actually used
    contributions: dict[str, float]  # points each factor contributed to base_score
    adjustments: list[Adjustment]
    core_ids: tuple[int, ...] = ()
    extras: tuple[int, ...] = ()

    @property
    def signature(self) -> str:
        return signature(self.item_ids)


def signature(item_ids) -> str:
    return "-".join(str(i) for i in sorted(item_ids))


def season_for(today: date, temp_c: float | None) -> str:
    month = today.month
    base = (
        "winter" if month in (12, 1, 2)
        else "spring" if month in (3, 4, 5)
        else "summer" if month in (6, 7, 8)
        else "autumn"
    )
    if temp_c is None:
        return base
    if temp_c >= 27:
        return "summer"
    if temp_c <= 13:
        return "winter"
    if base in ("summer", "winter"):
        return "spring" if month in (3, 4, 5, 6) else "autumn"
    return base
