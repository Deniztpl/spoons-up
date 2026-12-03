from datetime import date, datetime, time

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    Date,
    DateTime,
    Identity,
    SmallInteger,
    Text,
    Time,
    func,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base


class User(Base):
    __tablename__ = "users"
    __table_args__ = (
        CheckConstraint(
            "week_start_day BETWEEN 1 AND 7",
            name="week_start_day_range",
        ),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    email: Mapped[str] = mapped_column(Text, unique=True)
    password_hash: Mapped[str] = mapped_column(Text)
    timezone: Mapped[str] = mapped_column(Text)
    week_start_day: Mapped[int] = mapped_column(
        SmallInteger,
        default=1,
        server_default=text("1"),
    )
    # When the routine date turns; used by Routines only.
    routine_day_start: Mapped[time] = mapped_column(
        Time,
        default=time(2, 0),
        server_default=text("'02:00'"),
    )
    last_seen_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
    )
    # Start of the latest week whose results are frozen; null until the first freeze.
    last_frozen_week: Mapped[date | None] = mapped_column(Date)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
    )
