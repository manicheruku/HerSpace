"""Wardrobe request/response schemas."""

from datetime import date, datetime

from pydantic import BaseModel, Field, field_validator

from app.schemas.common import ORMModel
from app.wardrobe.vocab import (
    OCCASIONS,
    SEASONS,
    STYLES,
    Category,
    ItemStatus,
    Pattern,
)

_HEX = r"^#[0-9a-fA-F]{6}$"


def _clean_list(values: list[str], allowed: tuple[str, ...], label: str) -> list[str]:
    cleaned: list[str] = []
    for v in values:
        v = v.strip().lower()
        if v not in allowed:
            raise ValueError(f"Unknown {label}: {v}")
        if v not in cleaned:
            cleaned.append(v)
    return cleaned


class _ItemFields(BaseModel):
    @field_validator("styles", "occasions", "seasons", mode="after", check_fields=False)
    @classmethod
    def _validate_vocab(cls, value, info):
        allowed = {"styles": STYLES, "occasions": OCCASIONS, "seasons": SEASONS}[info.field_name]
        return _clean_list(value, allowed, info.field_name)


class ItemCreateFields(_ItemFields):
    """Metadata accompanying an uploaded photo (parsed from form fields)."""

    name: str = Field(min_length=1, max_length=120)
    category: Category
    primary_color: str = Field(min_length=1, max_length=30)
    primary_hex: str = Field(pattern=_HEX)
    secondary_color: str | None = Field(default=None, max_length=30)
    secondary_hex: str | None = Field(default=None, pattern=_HEX)
    pattern: Pattern = "solid"
    styles: list[str] = []
    occasions: list[str] = []
    seasons: list[str] = []
    notes: str | None = Field(default=None, max_length=1000)
    tidy_background: bool = True


class ItemUpdate(BaseModel):
    """Partial update; only provided fields are applied."""

    name: str | None = Field(default=None, min_length=1, max_length=120)
    category: Category | None = None
    primary_color: str | None = Field(default=None, min_length=1, max_length=30)
    primary_hex: str | None = Field(default=None, pattern=_HEX)
    secondary_color: str | None = Field(default=None, max_length=30)
    secondary_hex: str | None = Field(default=None, pattern=_HEX)
    pattern: Pattern | None = None
    styles: list[str] | None = None
    occasions: list[str] | None = None
    seasons: list[str] | None = None
    notes: str | None = Field(default=None, max_length=1000)
    status: ItemStatus | None = None

    @field_validator("styles", "occasions", "seasons", mode="after")
    @classmethod
    def _validate_optional(cls, value, info):
        if value is None:
            return value
        allowed = {"styles": STYLES, "occasions": OCCASIONS, "seasons": SEASONS}[info.field_name]
        return _clean_list(value, allowed, info.field_name)


class ItemRead(ORMModel):
    id: int
    name: str
    category: str
    primary_color: str
    primary_hex: str
    secondary_color: str | None
    secondary_hex: str | None
    pattern: str
    styles: list[str]
    occasions: list[str]
    seasons: list[str]
    notes: str | None
    status: str
    wear_count: int
    last_worn_on: date | None
    has_cutout: bool
    created_at: datetime
    needs_review: bool = False
    source: str = "item_photo"
    ai_used: bool = False
    ai_model: str | None = None
    garment_type: str | None = None
    palette: list[dict] = []
    review_reason: str | None = None


class AttrField(BaseModel):
    """One model-proposed attribute with its real confidence."""

    value: str | None
    confidence: float
    needs_review: bool
    alternatives: list[tuple[str, float]] = []


class Candidate(BaseModel):
    """One garment proposed for review (single photo, extracted from an outfit, or cropped)."""

    key: str
    source: str
    label: str
    preview_data_url: str
    has_cutout: bool
    name: str
    category: AttrField
    garment_type: AttrField
    pattern: AttrField
    styles: list[tuple[str, float]]
    occasions: list[tuple[str, float]]
    seasons: list[tuple[str, float]]
    palette: list[dict]
    needs_review: bool
    warnings: list[str]
    seg_confidence: float | None = None
    ai_used: bool
    model: str | None = None
    similar_items: list[dict] = []


class AnalysisResponse(BaseModel):
    token: str
    mode: str
    ai_status: str  # "ready" | "unavailable"
    original_data_url: str | None = None
    candidates: list[Candidate]
    notes: list[str]
    person_detected: bool
    scene: dict[str, float]
    timings: dict[str, int]
    suggested_mode: str | None = None


class CropRequest(BaseModel):
    box: tuple[float, float, float, float]  # x0, y0, x1, y1 as fractions of the photo


class AiStatus(BaseModel):
    available: bool
    loaded: bool
    loading: bool
    device: str
    models: dict[str, str]
    reason: str | None = None


class FactorOut(BaseModel):
    name: str
    label: str
    available: bool
    value: float | None
    weight: float
    points: float | None
    note: str


class AdjustmentOut(BaseModel):
    name: str
    points: float
    reason: str


class OutfitRead(BaseModel):
    id: int
    items: list[ItemRead]
    occasion: str | None
    is_favorite: bool
    score: float | None = None  # 0-100
    grade: str | None = None
    base_score: float | None = None
    factors: list[FactorOut] = []
    adjustments: list[AdjustmentOut] = []
    attributes: list[dict] = []
    explanation: str | None = None
    scored_on: date | None = None
    core_ids: list[int] = []
    times_worn: int = 0
    last_worn_on: date | None = None
    created_at: datetime


class OutfitCreate(BaseModel):
    item_ids: list[int] = Field(min_length=2, max_length=8)
    occasion: str | None = None


class GenerateRequest(BaseModel):
    occasion: str | None = None
    exclude_item_ids: list[int] = []
    limit: int = Field(default=8, ge=1, le=20)
    seed: int = 0  # bump to "regenerate" with a different mix of the near-best options

    @field_validator("occasion")
    @classmethod
    def _occ(cls, v):
        if v is not None and v not in OCCASIONS:
            raise ValueError("Unknown occasion")
        return v


class RankingStatsOut(BaseModel):
    tops: int = 0
    bottoms: int = 0
    dresses: int = 0
    considered: int = 0  # every valid combination that was scored
    shortlisted: int = 0  # sent to the image model
    visual_used: bool = False
    visual_cached: int = 0
    visual_computed: int = 0
    elapsed_ms: int = 0
    weights: dict[str, float] = {}


class GenerateResponse(BaseModel):
    outfits: list[OutfitRead]
    message: str | None = None  # shown when nothing can be built
    stats: RankingStatsOut | None = None


class FavoriteRequest(BaseModel):
    favorite: bool = True


class MarkWornRequest(BaseModel):
    worn_on: date | None = None
    note: str | None = Field(default=None, max_length=500)


class HistoryEntry(BaseModel):
    id: int
    worn_on: date
    note: str | None
    outfit: OutfitRead


class DailyRecommendation(BaseModel):
    date: date
    outfit: OutfitRead | None
    runners_up: int = 0
    stats: RankingStatsOut | None = None
    already_worn: bool
    weather: dict | None = None
    message: str | None = None
    skipped_count: int = 0


class Preferences(BaseModel):
    favorite_styles: list[str] = []
    favorite_colors: list[str] = []
    avoided_colors: list[str] = []

    @field_validator("favorite_styles")
    @classmethod
    def _styles(cls, v):
        return _clean_list(v, STYLES, "style")

    @field_validator("favorite_colors", "avoided_colors")
    @classmethod
    def _colors(cls, v):
        return [c.strip().lower() for c in v if c.strip()][:20]


class WardrobeSummary(BaseModel):
    item_count: int
    outfit_count: int
    favorite_count: int
    worn_today: bool
    by_category: dict[str, int]
    last_added: datetime | None

