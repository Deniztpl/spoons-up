import datetime as dt
from enum import StrEnum

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Identity,
    Index,
    Integer,
    Text,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base


class RoutineSlot(StrEnum):
    MORNING = "MORNING"
    NOON = "NOON"
    EVENING = "EVENING"


class RoutineItem(Base):
    __tablename__ = "routine_items"
    __table_args__ = (
        CheckConstraint("(parent_id IS NULL) = (slot IS NOT NULL)", name="slot_or_parent"),
        CheckConstraint(
            "slot IS NULL OR slot IN ('MORNING', 'NOON', 'EVENING')",
            name="slot_values",
        ),
        CheckConstraint(
            "deleted_on IS NULL OR deleted_on >= created_on",
            name="deleted_after_created",
        ),
        Index(
            "ix_routine_items_user_id_active",
            "user_id",
            postgresql_where=text("deleted_on IS NULL"),
        ),
        Index(
            "ix_routine_items_parent_id",
            "parent_id",
            postgresql_where=text("parent_id IS NOT NULL"),
        ),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    user_id: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey("users.id", ondelete="CASCADE"),
    )
    # Set only on a sub-item; nesting stays one level deep.
    parent_id: Mapped[int | None] = mapped_column(
        BigInteger,
        ForeignKey("routine_items.id", ondelete="CASCADE"),
    )
    title: Mapped[str] = mapped_column(Text)
    # Null on a sub-item, which takes its parent's slot.
    slot: Mapped[str | None] = mapped_column(Text)
    position: Mapped[int] = mapped_column(Integer)
    # Routine dates: the item counts from created_on up to, but not including, deleted_on.
    created_on: Mapped[dt.date] = mapped_column(Date)
    deleted_on: Mapped[dt.date | None] = mapped_column(Date)


class RoutineCheck(Base):
    __tablename__ = "routine_checks"
    __table_args__ = (UniqueConstraint("item_id", "date"),)

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    item_id: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey("routine_items.id", ondelete="CASCADE"),
    )
    date: Mapped[dt.date] = mapped_column(Date)
    checked_at: Mapped[dt.datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
    )
