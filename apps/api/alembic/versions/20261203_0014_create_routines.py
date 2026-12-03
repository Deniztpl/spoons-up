"""Create routine items and checks, and the routine day start.

Revision ID: 20261203_0014
Revises: 20261107_0013
Create Date: 2026-12-03

"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "20261203_0014"
down_revision: str | Sequence[str] | None = "20261107_0013"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "users",
        sa.Column(
            "routine_day_start",
            sa.Time(),
            server_default=sa.text("'02:00'"),
            nullable=False,
        ),
    )
    op.create_table(
        "routine_items",
        sa.Column("id", sa.BigInteger(), sa.Identity(), nullable=False),
        sa.Column("user_id", sa.BigInteger(), nullable=False),
        sa.Column("parent_id", sa.BigInteger(), nullable=True),
        sa.Column("title", sa.Text(), nullable=False),
        sa.Column("slot", sa.Text(), nullable=True),
        sa.Column("position", sa.Integer(), nullable=False),
        sa.Column("created_on", sa.Date(), nullable=False),
        sa.Column("deleted_on", sa.Date(), nullable=True),
        sa.CheckConstraint(
            "(parent_id IS NULL) = (slot IS NOT NULL)",
            name=op.f("ck_routine_items_slot_or_parent"),
        ),
        sa.CheckConstraint(
            "slot IS NULL OR slot IN ('MORNING', 'NOON', 'EVENING')",
            name=op.f("ck_routine_items_slot_values"),
        ),
        sa.CheckConstraint(
            "deleted_on IS NULL OR deleted_on >= created_on",
            name=op.f("ck_routine_items_deleted_after_created"),
        ),
        sa.ForeignKeyConstraint(
            ["parent_id"],
            ["routine_items.id"],
            name=op.f("fk_routine_items_parent_id_routine_items"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name=op.f("fk_routine_items_user_id_users"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_routine_items")),
    )
    op.create_index(
        "ix_routine_items_user_id_active",
        "routine_items",
        ["user_id"],
        unique=False,
        postgresql_where=sa.text("deleted_on IS NULL"),
    )
    op.create_index(
        "ix_routine_items_parent_id",
        "routine_items",
        ["parent_id"],
        unique=False,
        postgresql_where=sa.text("parent_id IS NOT NULL"),
    )
    op.create_table(
        "routine_checks",
        sa.Column("id", sa.BigInteger(), sa.Identity(), nullable=False),
        sa.Column("item_id", sa.BigInteger(), nullable=False),
        sa.Column("date", sa.Date(), nullable=False),
        sa.Column(
            "checked_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["item_id"],
            ["routine_items.id"],
            name=op.f("fk_routine_checks_item_id_routine_items"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_routine_checks")),
        sa.UniqueConstraint("item_id", "date", name=op.f("uq_routine_checks_item_id")),
    )


def downgrade() -> None:
    op.drop_table("routine_checks")
    op.drop_index("ix_routine_items_parent_id", table_name="routine_items")
    op.drop_index("ix_routine_items_user_id_active", table_name="routine_items")
    op.drop_table("routine_items")
    op.drop_column("users", "routine_day_start")
