from datetime import datetime
from typing import Any

from sqlalchemy import delete, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.models import NotificationSettings, Reminder, User


class NotificationRepository:
    def __init__(self, session: Session) -> None:
        self.session = session

    def get_settings(self, *, user_id: int) -> NotificationSettings | None:
        return self.session.get(NotificationSettings, user_id)

    def get_settings_and_lock(self, *, user_id: int) -> NotificationSettings | None:
        return self.session.scalar(
            select(NotificationSettings)
            .where(NotificationSettings.user_id == user_id)
            .with_for_update()
            .execution_options(populate_existing=True)
        )

    def list_user_ids(self, *, seen_since: datetime) -> list[int]:
        query = (
            select(NotificationSettings.user_id)
            .join(User, User.id == NotificationSettings.user_id)
            .where(User.last_seen_at >= seen_since)
            .order_by(NotificationSettings.user_id)
        )
        return list(self.session.scalars(query))

    def create_settings_if_missing(self, *, user_id: int, topic: str) -> None:
        self.session.execute(
            insert(NotificationSettings)
            .values(user_id=user_id, enabled=False, topic=topic)
            .on_conflict_do_nothing(index_elements=[NotificationSettings.user_id])
        )

    def update_settings(
        self,
        *,
        settings: NotificationSettings,
        enabled: bool | None,
        app_url: str | None,
        task_reminder_minutes: int | None,
        update_task_reminder_minutes: bool,
    ) -> NotificationSettings:
        if enabled is not None:
            settings.enabled = enabled
        if app_url is not None:
            settings.app_url = app_url
        if update_task_reminder_minutes:
            settings.task_reminder_minutes = task_reminder_minutes
        self.session.flush()
        return settings

    def set_failed_at(self, *, settings: NotificationSettings, failed_at: datetime | None) -> None:
        settings.failed_at = failed_at
        self.session.flush()

    def list_reminders(self, *, user_id: int) -> list[Reminder]:
        query = (
            select(Reminder)
            .where(Reminder.user_id == user_id)
            .order_by(Reminder.scheduled_at, Reminder.id)
        )
        return list(self.session.scalars(query))

    def create_reminder(
        self,
        *,
        user_id: int,
        key: str,
        scheduled_at: datetime,
        sent_at: datetime,
    ) -> Reminder:
        reminder = Reminder(
            user_id=user_id,
            key=key,
            scheduled_at=scheduled_at,
            sent_at=sent_at,
        )
        self.session.add(reminder)
        self.session.flush()
        return reminder

    def set_payload(self, *, reminder: Reminder, payload: dict[str, Any] | None) -> None:
        reminder.payload = payload
        self.session.flush()

    def delete_reminder(self, *, reminder: Reminder) -> None:
        self.session.delete(reminder)
        self.session.flush()

    def delete_reminders_until(self, *, user_id: int, until: datetime) -> None:
        self.session.execute(
            delete(Reminder).where(Reminder.user_id == user_id, Reminder.scheduled_at <= until)
        )
