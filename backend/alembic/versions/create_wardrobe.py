"""create wardrobe tables

Revision ID: create_wardrobe
Revises: create_memories
Create Date: 2026-12-08 12:00:00.000000
"""

from collections.abc import Sequence

from alembic import op
import sqlalchemy as sa

revision: str = "create_wardrobe"
down_revision: str | None = "create_memories"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def _ts(name: str) -> sa.Column:
    return sa.Column(name, sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False)


def upgrade() -> None:
    op.create_table(
        "wardrobe_items",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("name", sa.String(120), nullable=False),
        sa.Column("category", sa.String(20), nullable=False),
        sa.Column("primary_color", sa.String(30), nullable=False),
        sa.Column("primary_hex", sa.String(7), nullable=False),
        sa.Column("secondary_color", sa.String(30), nullable=True),
        sa.Column("secondary_hex", sa.String(7), nullable=True),
        sa.Column("pattern", sa.String(20), nullable=False),
        sa.Column("styles", sa.JSON(), nullable=False),
        sa.Column("occasions", sa.JSON(), nullable=False),
        sa.Column("seasons", sa.JSON(), nullable=False),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("status", sa.String(20), server_default="available", nullable=False),
        sa.Column("wear_count", sa.Integer(), server_default="0", nullable=False),
        sa.Column("last_worn_on", sa.Date(), nullable=True),
        sa.Column("has_cutout", sa.Boolean(), nullable=False),
        sa.Column("image_data", sa.LargeBinary(), nullable=False),
        sa.Column("thumb_data", sa.LargeBinary(), nullable=False),
        sa.Column("image_mime", sa.String(30), nullable=False),
        _ts("created_at"),
        _ts("updated_at"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_wardrobe_items_user_id", "wardrobe_items", ["user_id"])
    op.create_index("ix_wardrobe_items_category", "wardrobe_items", ["category"])

    op.create_table(
        "wardrobe_outfits",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("signature", sa.String(200), nullable=False),
        sa.Column("occasion", sa.String(30), nullable=True),
        sa.Column("is_favorite", sa.Boolean(), nullable=False),
        sa.Column("favorited_at", sa.DateTime(timezone=True), nullable=True),
        _ts("created_at"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("user_id", "signature", name="uq_outfit_signature"),
    )
    op.create_index("ix_wardrobe_outfits_user_id", "wardrobe_outfits", ["user_id"])
    op.create_index("ix_wardrobe_outfits_is_favorite", "wardrobe_outfits", ["is_favorite"])

    op.create_table(
        "wardrobe_outfit_items",
        sa.Column("outfit_id", sa.Integer(), nullable=False),
        sa.Column("item_id", sa.Integer(), nullable=False),
        sa.ForeignKeyConstraint(["outfit_id"], ["wardrobe_outfits.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["item_id"], ["wardrobe_items.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("outfit_id", "item_id"),
    )
    op.create_index("ix_wardrobe_outfit_items_item_id", "wardrobe_outfit_items", ["item_id"])

    op.create_table(
        "wardrobe_outfit_history",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("outfit_id", sa.Integer(), nullable=False),
        sa.Column("worn_on", sa.Date(), nullable=False),
        sa.Column("note", sa.Text(), nullable=True),
        _ts("created_at"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["outfit_id"], ["wardrobe_outfits.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("user_id", "worn_on", name="uq_history_day"),
    )
    op.create_index("ix_wardrobe_outfit_history_user_id", "wardrobe_outfit_history", ["user_id"])
    op.create_index("ix_wardrobe_outfit_history_outfit_id", "wardrobe_outfit_history", ["outfit_id"])
    op.create_index("ix_wardrobe_outfit_history_worn_on", "wardrobe_outfit_history", ["worn_on"])

    op.create_table(
        "wardrobe_daily_picks",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("pick_date", sa.Date(), nullable=False),
        sa.Column("outfit_id", sa.Integer(), nullable=True),
        sa.Column("skipped_outfit_ids", sa.JSON(), nullable=False),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["outfit_id"], ["wardrobe_outfits.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("user_id", "pick_date", name="uq_daily_pick_day"),
    )
    op.create_index("ix_wardrobe_daily_picks_user_id", "wardrobe_daily_picks", ["user_id"])

    op.create_table(
        "wardrobe_preferences",
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("favorite_styles", sa.JSON(), nullable=False),
        sa.Column("favorite_colors", sa.JSON(), nullable=False),
        sa.Column("avoided_colors", sa.JSON(), nullable=False),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("user_id"),
    )


def downgrade() -> None:
    op.drop_table("wardrobe_preferences")
    op.drop_table("wardrobe_daily_picks")
    op.drop_table("wardrobe_outfit_history")
    op.drop_table("wardrobe_outfit_items")
    op.drop_table("wardrobe_outfits")
    op.drop_table("wardrobe_items")
