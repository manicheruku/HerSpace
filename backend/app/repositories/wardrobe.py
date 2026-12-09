"""Persistence layer for the wardrobe module (every query is scoped to a user)."""

from datetime import date, datetime, timedelta, timezone

from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session, undefer

from app.models.wardrobe import (
    WardrobeDailyPick,
    WardrobeItem,
    WardrobeOutfit,
    WardrobeOutfitHistory,
    WardrobeOutfitItem,
    WardrobePreference,
)


class WardrobeRepository:
    def __init__(self, db: Session) -> None:
        self.db = db

    # -- items ------------------------------------------------------------ #
    def list_items(
        self, user_id: int, *, category: str | None = None, status: str | None = None,
        query: str | None = None,
    ) -> list[WardrobeItem]:
        stmt = select(WardrobeItem).where(WardrobeItem.user_id == user_id)
        if category:
            stmt = stmt.where(WardrobeItem.category == category)
        if status:
            stmt = stmt.where(WardrobeItem.status == status)
        if query:
            pattern = f"%{query.replace('%', '').replace('_', '')}%"
            stmt = stmt.where(
                WardrobeItem.name.ilike(pattern) | WardrobeItem.primary_color.ilike(pattern)
            )
        stmt = stmt.order_by(WardrobeItem.created_at.desc(), WardrobeItem.id.desc())
        return list(self.db.scalars(stmt).all())

    def get_item(self, item_id: int, user_id: int, *, with_images: bool = False) -> WardrobeItem | None:
        stmt = select(WardrobeItem).where(WardrobeItem.id == item_id, WardrobeItem.user_id == user_id)
        if with_images:
            stmt = stmt.options(undefer(WardrobeItem.image_data), undefer(WardrobeItem.thumb_data))
        return self.db.scalars(stmt).first()

    def get_items(self, item_ids: list[int], user_id: int, *, with_images: bool = False) -> list[WardrobeItem]:
        if not item_ids:
            return []
        stmt = select(WardrobeItem).where(WardrobeItem.id.in_(item_ids), WardrobeItem.user_id == user_id)
        if with_images:
            stmt = stmt.options(undefer(WardrobeItem.image_data))
        return list(self.db.scalars(stmt).all())

    def add(self, obj) -> None:
        self.db.add(obj)

    def commit(self) -> None:
        self.db.commit()

    def delete_obj(self, obj) -> None:
        self.db.delete(obj)

    # -- outfits ---------------------------------------------------------- #
    def get_outfit(self, outfit_id: int, user_id: int) -> WardrobeOutfit | None:
        stmt = select(WardrobeOutfit).where(WardrobeOutfit.id == outfit_id, WardrobeOutfit.user_id == user_id)
        return self.db.scalars(stmt).first()

    def get_outfits(self, ids: list[int], user_id: int) -> list[WardrobeOutfit]:
        if not ids:
            return []
        stmt = select(WardrobeOutfit).where(WardrobeOutfit.id.in_(ids), WardrobeOutfit.user_id == user_id)
        return list(self.db.scalars(stmt).all())

    def outfit_by_signature(self, user_id: int, sig: str) -> WardrobeOutfit | None:
        stmt = select(WardrobeOutfit).where(WardrobeOutfit.user_id == user_id, WardrobeOutfit.signature == sig)
        return self.db.scalars(stmt).first()

    def list_outfits(self, user_id: int, *, favorites_only: bool = False, limit: int = 100) -> list[WardrobeOutfit]:
        stmt = select(WardrobeOutfit).where(WardrobeOutfit.user_id == user_id)
        if favorites_only:
            stmt = stmt.where(WardrobeOutfit.is_favorite.is_(True))
            stmt = stmt.order_by(WardrobeOutfit.favorited_at.desc(), WardrobeOutfit.id.desc())
        else:
            stmt = stmt.order_by(WardrobeOutfit.id.desc())
        return list(self.db.scalars(stmt.limit(limit)).all())

    def outfits_containing(self, item_id: int, user_id: int) -> list[WardrobeOutfit]:
        stmt = (
            select(WardrobeOutfit)
            .join(WardrobeOutfitItem, WardrobeOutfitItem.outfit_id == WardrobeOutfit.id)
            .where(WardrobeOutfitItem.item_id == item_id, WardrobeOutfit.user_id == user_id)
        )
        return list(self.db.scalars(stmt).all())

    def outfit_count(self, user_id: int) -> tuple[int, int]:
        total = self.db.scalar(select(func.count(WardrobeOutfit.id)).where(WardrobeOutfit.user_id == user_id)) or 0
        favs = self.db.scalar(
            select(func.count(WardrobeOutfit.id)).where(
                WardrobeOutfit.user_id == user_id, WardrobeOutfit.is_favorite.is_(True)
            )
        ) or 0
        return int(total), int(favs)

    def prune_stale_outfits(self, user_id: int, days: int = 14) -> None:
        """Drop generated-but-unused outfits so generating repeatedly can't bloat the table."""
        cutoff = datetime.now(timezone.utc) - timedelta(days=days)
        in_history = select(WardrobeOutfitHistory.outfit_id).where(WardrobeOutfitHistory.user_id == user_id)
        in_picks = select(WardrobeDailyPick.outfit_id).where(
            WardrobeDailyPick.user_id == user_id, WardrobeDailyPick.outfit_id.is_not(None)
        )
        stale = list(self.db.scalars(
            select(WardrobeOutfit).where(
                WardrobeOutfit.user_id == user_id,
                WardrobeOutfit.is_favorite.is_(False),
                WardrobeOutfit.created_at < cutoff,
                WardrobeOutfit.id.not_in(in_history),
                WardrobeOutfit.id.not_in(in_picks),
            )
        ).all())
        for outfit in stale:
            self.db.delete(outfit)

    # -- history ---------------------------------------------------------- #
    def history_for_day(self, user_id: int, day: date) -> WardrobeOutfitHistory | None:
        stmt = select(WardrobeOutfitHistory).where(
            WardrobeOutfitHistory.user_id == user_id, WardrobeOutfitHistory.worn_on == day
        )
        return self.db.scalars(stmt).first()

    def history_range(self, user_id: int, start: date, end: date) -> list[WardrobeOutfitHistory]:
        stmt = (
            select(WardrobeOutfitHistory)
            .where(
                WardrobeOutfitHistory.user_id == user_id,
                WardrobeOutfitHistory.worn_on >= start,
                WardrobeOutfitHistory.worn_on <= end,
            )
            .order_by(WardrobeOutfitHistory.worn_on.desc())
        )
        return list(self.db.scalars(stmt).all())

    def history_for_outfit(self, outfit_id: int, user_id: int) -> list[WardrobeOutfitHistory]:
        stmt = select(WardrobeOutfitHistory).where(
            WardrobeOutfitHistory.outfit_id == outfit_id, WardrobeOutfitHistory.user_id == user_id
        ).order_by(WardrobeOutfitHistory.worn_on.desc())
        return list(self.db.scalars(stmt).all())

    def recompute_wear(self, item_ids: list[int], user_id: int) -> None:
        """Rebuild ``wear_count`` / ``last_worn_on`` from the diary (the source of truth)."""
        for item in self.get_items(item_ids, user_id):
            row = self.db.execute(
                select(func.count(WardrobeOutfitHistory.id), func.max(WardrobeOutfitHistory.worn_on))
                .join(WardrobeOutfitItem, WardrobeOutfitItem.outfit_id == WardrobeOutfitHistory.outfit_id)
                .where(WardrobeOutfitItem.item_id == item.id, WardrobeOutfitHistory.user_id == user_id)
            ).one()
            item.wear_count = int(row[0] or 0)
            item.last_worn_on = row[1]

    # -- daily pick & prefs ---------------------------------------------- #
    def get_pick(self, user_id: int, day: date) -> WardrobeDailyPick | None:
        stmt = select(WardrobeDailyPick).where(
            WardrobeDailyPick.user_id == user_id, WardrobeDailyPick.pick_date == day
        )
        return self.db.scalars(stmt).first()

    def get_preferences(self, user_id: int) -> WardrobePreference | None:
        return self.db.get(WardrobePreference, user_id)

    def delete_picks_for_outfits(self, outfit_ids: list[int]) -> None:
        if outfit_ids:
            self.db.execute(
                delete(WardrobeDailyPick).where(WardrobeDailyPick.outfit_id.in_(outfit_ids))
            )
