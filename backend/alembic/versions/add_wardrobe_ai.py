"""wardrobe AI analysis fields and pair-score cache

Revision ID: add_wardrobe_ai
Revises: create_wardrobe
Create Date: 2026-12-09 10:00:00.000000
"""

from collections.abc import Sequence

from alembic import op
import sqlalchemy as sa

revision: str = "add_wardrobe_ai"
down_revision: str | None = "create_wardrobe"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    with op.batch_alter_table("wardrobe_items") as batch:
        batch.add_column(sa.Column("embedding", sa.LargeBinary(), nullable=True))
        batch.add_column(sa.Column("ai_attributes", sa.JSON(), nullable=True))
        batch.add_column(sa.Column("analysis_model", sa.String(80), nullable=True))
        batch.add_column(sa.Column("source", sa.String(20), server_default="item_photo", nullable=False))
        batch.add_column(sa.Column("needs_review", sa.Boolean(), server_default="0", nullable=False))
        batch.add_column(sa.Column("revision", sa.Integer(), server_default="1", nullable=False))

    with op.batch_alter_table("wardrobe_outfits") as batch:
        batch.add_column(sa.Column("core_signature", sa.String(200), server_default="", nullable=False))
        batch.add_column(sa.Column("score", sa.Float(), nullable=True))
        batch.add_column(sa.Column("result", sa.JSON(), nullable=True))
        batch.create_index("ix_wardrobe_outfits_core_signature", ["core_signature"])
    # Outfits made before core signatures existed: fall back to the full signature.
    op.execute("UPDATE wardrobe_outfits SET core_signature = signature WHERE core_signature = ''")

    op.create_table(
        "wardrobe_pair_scores",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("group_key", sa.String(120), nullable=False),
        sa.Column("coordination", sa.Float(), nullable=False),
        sa.Column("model", sa.String(80), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("user_id", "group_key", name="uq_pair_group"),
    )
    op.create_index("ix_wardrobe_pair_scores_user_id", "wardrobe_pair_scores", ["user_id"])


def downgrade() -> None:
    op.drop_table("wardrobe_pair_scores")
    with op.batch_alter_table("wardrobe_outfits") as batch:
        batch.drop_index("ix_wardrobe_outfits_core_signature")
        for col in ("result", "score", "core_signature"):
            batch.drop_column(col)
    with op.batch_alter_table("wardrobe_items") as batch:
        for col in ("revision", "needs_review", "source", "analysis_model", "ai_attributes", "embedding"):
            batch.drop_column(col)
