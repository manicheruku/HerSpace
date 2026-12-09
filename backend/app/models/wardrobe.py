"""ORM models for the My Wardrobe module.

Images are stored in the database (resized, so a few dozen KB each) rather than
on disk: the production host has an ephemeral filesystem, and this keeps the
feature working on the existing PostgreSQL database with zero extra infrastructure.
"""

from datetime import date, datetime

from sqlalchemy import (
    JSON,
    Date,
    DateTime,
    ForeignKey,
    Integer,
    LargeBinary,
    String,
    Text,
    Float,
    UniqueConstraint,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base
from app.models.base import IntIDMixin, TimestampMixin


class WardrobeItem(IntIDMixin, TimestampMixin, Base):
    """A single garment the user owns."""

    __tablename__ = "wardrobe_items"

    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False
    )
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    category: Mapped[str] = mapped_column(String(20), nullable=False, index=True)
    primary_color: Mapped[str] = mapped_column(String(30), nullable=False)
    primary_hex: Mapped[str] = mapped_column(String(7), nullable=False)
    secondary_color: Mapped[str | None] = mapped_column(String(30), nullable=True)
    secondary_hex: Mapped[str | None] = mapped_column(String(7), nullable=True)
    pattern: Mapped[str] = mapped_column(String(20), default="solid", nullable=False)
    styles: Mapped[list[str]] = mapped_column(JSON, default=list, nullable=False)
    occasions: Mapped[list[str]] = mapped_column(JSON, default=list, nullable=False)
    seasons: Mapped[list[str]] = mapped_column(JSON, default=list, nullable=False)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    status: Mapped[str] = mapped_column(
        String(20), default="available", server_default="available", nullable=False
    )
    wear_count: Mapped[int] = mapped_column(
        Integer, default=0, server_default="0", nullable=False
    )
    last_worn_on: Mapped[date | None] = mapped_column(Date, nullable=True)
    has_cutout: Mapped[bool] = mapped_column(default=False, nullable=False)

    # --- AI analysis (persisted so inference never reruns for a saved image) ---
    # float16 FashionCLIP embedding (512 values), L2-normalised.
    embedding: Mapped[bytes | None] = mapped_column(LargeBinary, nullable=True, deferred=True)
    # Per-attribute probability distributions, colour palette and confidences.
    ai_attributes: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    analysis_model: Mapped[str | None] = mapped_column(String(80), nullable=True)
    source: Mapped[str] = mapped_column(
        String(20), default="item_photo", server_default="item_photo", nullable=False
    )
    needs_review: Mapped[bool] = mapped_column(default=False, server_default="0", nullable=False)
    # Bumped whenever scoring-relevant attributes change; invalidates cached pair scores.
    revision: Mapped[int] = mapped_column(Integer, default=1, server_default="1", nullable=False)

    image_data: Mapped[bytes] = mapped_column(LargeBinary, nullable=False, deferred=True)
    thumb_data: Mapped[bytes] = mapped_column(LargeBinary, nullable=False, deferred=True)
    image_mime: Mapped[str] = mapped_column(String(30), nullable=False)


class WardrobeOutfit(IntIDMixin, Base):
    """A unique combination of items. ``signature`` dedupes per user."""

    __tablename__ = "wardrobe_outfits"
    __table_args__ = (UniqueConstraint("user_id", "signature", name="uq_outfit_signature"),)

    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False
    )
    signature: Mapped[str] = mapped_column(String(200), nullable=False)
    # Signature of just the core pieces (dress, or top+bottom): history, favourites
    # and "don't repeat" all key on this so optional extras don't hide repeats.
    core_signature: Mapped[str] = mapped_column(String(200), default="", server_default="", nullable=False, index=True)
    occasion: Mapped[str | None] = mapped_column(String(30), nullable=True)
    # Last scoring result (score, per-factor breakdown, explanation, attributes used).
    score: Mapped[float | None] = mapped_column(Float, nullable=True)
    result: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    is_favorite: Mapped[bool] = mapped_column(default=False, nullable=False, index=True)
    favorited_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    items: Mapped[list["WardrobeOutfitItem"]] = relationship(
        back_populates="outfit", cascade="all, delete-orphan", lazy="selectin"
    )


class WardrobeOutfitItem(Base):
    """Association between an outfit and its garments."""

    __tablename__ = "wardrobe_outfit_items"

    outfit_id: Mapped[int] = mapped_column(
        ForeignKey("wardrobe_outfits.id", ondelete="CASCADE"), primary_key=True
    )
    item_id: Mapped[int] = mapped_column(
        ForeignKey("wardrobe_items.id", ondelete="CASCADE"), primary_key=True, index=True
    )

    outfit: Mapped[WardrobeOutfit] = relationship(back_populates="items")


class WardrobeOutfitHistory(IntIDMixin, Base):
    """Diary entry: the outfit worn on a given day (one per user per day)."""

    __tablename__ = "wardrobe_outfit_history"
    __table_args__ = (UniqueConstraint("user_id", "worn_on", name="uq_history_day"),)

    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False
    )
    outfit_id: Mapped[int] = mapped_column(
        ForeignKey("wardrobe_outfits.id", ondelete="CASCADE"), index=True, nullable=False
    )
    worn_on: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    note: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )


class WardrobeDailyPick(IntIDMixin, Base):
    """The outfit currently suggested for a day, plus ones she already skipped."""

    __tablename__ = "wardrobe_daily_picks"
    __table_args__ = (UniqueConstraint("user_id", "pick_date", name="uq_daily_pick_day"),)

    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False
    )
    pick_date: Mapped[date] = mapped_column(Date, nullable=False)
    outfit_id: Mapped[int | None] = mapped_column(
        ForeignKey("wardrobe_outfits.id", ondelete="SET NULL"), nullable=True
    )
    skipped_outfit_ids: Mapped[list[int]] = mapped_column(JSON, default=list, nullable=False)


class WardrobePreference(Base):
    """Per-user style preferences that nudge the ranking."""

    __tablename__ = "wardrobe_preferences"

    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), primary_key=True
    )
    favorite_styles: Mapped[list[str]] = mapped_column(JSON, default=list, nullable=False)
    favorite_colors: Mapped[list[str]] = mapped_column(JSON, default=list, nullable=False)
    avoided_colors: Mapped[list[str]] = mapped_column(JSON, default=list, nullable=False)


class WardrobePairScore(IntIDMixin, Base):
    """Cached FashionCLIP coordination score for a pair/group of items.

    The expensive part of ranking is the image-model call on a composite of the
    pieces; everything else is cheap arithmetic. Rows are valid only while both
    item revisions match, so editing an item transparently invalidates them.
    """

    __tablename__ = "wardrobe_pair_scores"
    __table_args__ = (UniqueConstraint("user_id", "group_key", name="uq_pair_group"),)

    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False
    )
    group_key: Mapped[str] = mapped_column(String(120), nullable=False)  # "12:3-15:1" (id:revision, sorted)
    coordination: Mapped[float] = mapped_column(Float, nullable=False)
    model: Mapped[str] = mapped_column(String(80), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
