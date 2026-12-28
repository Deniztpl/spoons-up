"""Create meals and the days they were eaten.

Revision ID: 20261228_0018
Revises: 20261228_0017
Create Date: 2026-12-28

"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "20261228_0018"
down_revision: str | Sequence[str] | None = "20261228_0017"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "meals",
        sa.Column("id", sa.BigInteger(), sa.Identity(), nullable=False),
        sa.Column("user_id", sa.BigInteger(), nullable=False),
        sa.Column("title", sa.Text(), nullable=False),
        sa.Column("byweekday", postgresql.ARRAY(sa.SmallInteger()), nullable=False),
        sa.Column("start_time", sa.Time(), nullable=False),
        sa.Column("duration_minutes", sa.Integer(), nullable=False),
        sa.Column("show_on_calendar", sa.Boolean(), server_default=sa.true(), nullable=False),
        sa.Column("notify", sa.Boolean(), server_default=sa.true(), nullable=False),
        sa.Column("created_on", sa.Date(), nullable=False),
        sa.CheckConstraint(
            "cardinality(byweekday) BETWEEN 1 AND 7",
            name=op.f("ck_meals_byweekday_size"),
        ),
        sa.CheckConstraint(
            "byweekday <@ ARRAY[1, 2, 3, 4, 5, 6, 7]::smallint[]",
            name=op.f("ck_meals_byweekday_values"),
        ),
        sa.CheckConstraint(
            "duration_minutes BETWEEN 1 AND 1440",
            name=op.f("ck_meals_duration_minutes_range"),
        ),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name=op.f("fk_meals_user_id_users"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_meals")),
    )
    op.create_index("ix_meals_user_id", "meals", ["user_id"], unique=False)
    op.create_table(
        "meal_entries",
        sa.Column("id", sa.BigInteger(), sa.Identity(), nullable=False),
        sa.Column("meal_id", sa.BigInteger(), nullable=False),
        sa.Column("date", sa.Date(), nullable=False),
        sa.Column(
            "eaten_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["meal_id"],
            ["meals.id"],
            name=op.f("fk_meal_entries_meal_id_meals"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_meal_entries")),
        sa.UniqueConstraint("meal_id", "date", name=op.f("uq_meal_entries_meal_id")),
    )


def downgrade() -> None:
    op.drop_table("meal_entries")
    op.drop_index("ix_meals_user_id", table_name="meals")
    op.drop_table("meals")
