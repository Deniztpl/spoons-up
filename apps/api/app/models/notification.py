from datetime import datetime
from typing import Any

from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Identity,
    SmallInteger,
    Text,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base

DEFAULT_TASK_REMINDER_MINUTES = 5


class NotificationSettings(Base):
    __tablename__ = "notification_settings"
    __table_args__ = (
        CheckConstraint(
            "task_reminder_minutes BETWEEN 0 AND 60",
            name="task_reminder_minutes_range",
        ),
    )

    user_id: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey("users.id", ondelete="CASCADE"),
        primary_key=True,
    )
    enabled: Mapped[bool] = mapped_column(Boolean)
    # Whoever knows an ntfy topic can read it, so it is random. It outlives turning
    # notifications off, so the phone's subscription still works when they come back.
    topic: Mapped[str] = mapped_column(Text, unique=True)
    # The web client's address, opened when a notification is tapped.
    app_url: Mapped[str | None] = mapped_column(Text)
    # How long before a task its reminder arrives; null sends none for tasks.
    task_reminder_minutes: Mapped[int | None] = mapped_column(
        SmallInteger,
        default=DEFAULT_TASK_REMINDER_MINUTES,
        server_default=text(str(DEFAULT_TASK_REMINDER_MINUTES)),
    )
    # Set while ntfy has not taken every reminder it should hold.
    failed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
    )


class Reminder(Base):
    """A notification handed to ntfy, kept so a later change can cancel it. It stays for an hour
    after its time, so that its task is not announced twice."""

    __tablename__ = "reminders"
    __table_args__ = (UniqueConstraint("user_id", "key"),)

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    user_id: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey("users.id", ondelete="CASCADE"),
    )
    # The message's ntfy sequence ID: what it announces and how long before.
    key: Mapped[str] = mapped_column(Text)
    scheduled_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    # The message as ntfy has it: title, message, priority and click. Null from before a request
    # until its answer, so a change whose answer is lost is sent again.
    payload: Mapped[dict[str, Any] | None] = mapped_column(JSONB(none_as_null=True))
    # When it was last handed to ntfy.
    sent_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
