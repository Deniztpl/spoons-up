import datetime as dt

from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Identity,
    Index,
    Integer,
    SmallInteger,
    Text,
    Time,
    UniqueConstraint,
    func,
    true,
)
from sqlalchemy.dialects.postgresql import ARRAY
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base


class Meal(Base):
    """A meal's schedule. What was eaten is in its entries, one per day."""

    __tablename__ = "meals"
    __table_args__ = (
        CheckConstraint(
            "cardinality(byweekday) BETWEEN 1 AND 7",
            name="byweekday_size",
        ),
        CheckConstraint(
            "byweekday <@ ARRAY[1, 2, 3, 4, 5, 6, 7]::smallint[]",
            name="byweekday_values",
        ),
        CheckConstraint(
            "duration_minutes BETWEEN 1 AND 1440",
            name="duration_minutes_range",
        ),
        Index("ix_meals_user_id", "user_id"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    user_id: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey("users.id", ondelete="CASCADE"),
    )
    title: Mapped[str] = mapped_column(Text)
    byweekday: Mapped[list[int]] = mapped_column(ARRAY(SmallInteger))
    start_time: Mapped[dt.time] = mapped_column(Time)
    duration_minutes: Mapped[int] = mapped_column(Integer)
    # Whether Week draws it. The Nutrition page always has it.
    show_on_calendar: Mapped[bool] = mapped_column(
        Boolean,
        default=True,
        server_default=true(),
    )
    # Whether its start sends a notification.
    notify: Mapped[bool] = mapped_column(Boolean, default=True, server_default=true())
    # The local date it was added; earlier days do not ask for it.
    created_on: Mapped[dt.date] = mapped_column(Date)


class MealEntry(Base):
    __tablename__ = "meal_entries"
    __table_args__ = (UniqueConstraint("meal_id", "date"),)

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    meal_id: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey("meals.id", ondelete="CASCADE"),
    )
    date: Mapped[dt.date] = mapped_column(Date)
    eaten_at: Mapped[dt.datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
    )
