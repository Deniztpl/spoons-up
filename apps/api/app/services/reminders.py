import logging
from dataclasses import dataclass
from datetime import UTC, date, datetime, time, timedelta
from typing import Any
from zoneinfo import ZoneInfo

from sqlalchemy.orm import Session

from app.core.ntfy import NtfyClient, NtfyError
from app.models import NotificationSettings, Reminder
from app.repositories.blocks import BlockRepository
from app.repositories.meals import MealRepository
from app.repositories.notifications import NotificationRepository
from app.repositories.tasks import TaskRepository
from app.repositories.users import UserRepository
from app.services.meals import is_planned

logger = logging.getLogger(__name__)

# ntfy holds a day of reminders, so an hourly run that fails or never comes loses none of them.
REMINDER_WINDOW = timedelta(hours=24)
# ntfy holds a message for at least 10 seconds; one due sooner than this is sent at once.
SEND_NOW_WITHIN = timedelta(seconds=30)
# ntfy.sh stores a message up to a second after taking it, and a cancel before that is lost.
SETTLED_AFTER = timedelta(seconds=10)
# How long a delivered reminder is remembered: a task starts at most an hour after its own.
KEPT_AFTER_DELIVERY = timedelta(hours=1)
# ntfy's highest priority, the only one its app can keep ringing until it is dismissed.
ALARM_PRIORITY = 5
# Shown and heard at once like a message, without ringing on: a meal should not sound an alarm.
MEAL_PRIORITY = 4
TITLE_LIMIT = 200


@dataclass(frozen=True, slots=True)
class DueReminder:
    key: str
    scheduled_at: datetime
    # What `NtfyClient.publish` takes: title, message, priority and click.
    payload: dict[str, Any]


class ReminderService:
    def __init__(
        self,
        session: Session,
        notification_repository: NotificationRepository,
        user_repository: UserRepository,
        task_repository: TaskRepository,
        block_repository: BlockRepository,
        meal_repository: MealRepository,
        ntfy_client: NtfyClient,
    ) -> None:
        self.session = session
        self.notification_repository = notification_repository
        self.user_repository = user_repository
        self.task_repository = task_repository
        self.block_repository = block_repository
        self.meal_repository = meal_repository
        self.ntfy_client = ntfy_client

    def sync(
        self,
        *,
        user_id: int,
        now: datetime | None = None,
        is_after_write: bool = False,
    ) -> None:
        """Makes the reminders ntfy holds for a user match their next 24 hours.

        The settings row stays locked meanwhile, so two syncs never interleave. When ntfy fails,
        the rest waits for the next sync."""
        arrived_at = now or datetime.now(UTC)
        with self.session.begin():
            settings = self.notification_repository.get_settings_and_lock(user_id=user_id)
            if settings is None:
                return
            if (
                is_after_write
                and settings.failed_at is not None
                and settings.failed_at >= arrived_at
            ):
                # ntfy failed while this write waited for its turn. Trying again here would
                # add up its timeouts, one for every waiting write.
                return
            observed_at = now or datetime.now(UTC)
            self.notification_repository.delete_reminders_until(
                user_id=user_id,
                until=observed_at - KEPT_AFTER_DELIVERY,
            )
            reminders = self.notification_repository.list_reminders(user_id=user_id)
            held = {
                reminder.key: reminder
                for reminder in reminders
                if reminder.scheduled_at > observed_at
            }
            delivered = {
                reminder.key
                for reminder in reminders
                if reminder.scheduled_at <= observed_at and reminder.payload is not None
            }
            due = (
                self._due_reminders(settings, delivered, now=observed_at)
                if settings.enabled
                else []
            )
            try:
                self._send_changes(settings, held, due, now=observed_at)
            except NtfyError as error:
                logger.warning("Reminders wait for the next sync: %s", error)
                self.notification_repository.set_failed_at(
                    settings=settings,
                    failed_at=now or datetime.now(UTC),
                )
            else:
                self.notification_repository.set_failed_at(settings=settings, failed_at=None)

    def _send_changes(
        self,
        settings: NotificationSettings,
        held: dict[str, Reminder],
        due: list[DueReminder],
        *,
        now: datetime,
    ) -> None:
        """Cancels, replaces and publishes. A row has no payload from before its request until the
        answer: ntfy may have done what it never confirmed, so the next sync asks again."""
        due_keys = {reminder.key for reminder in due}
        for key, current in held.items():
            if key in due_keys:
                continue
            self.notification_repository.set_payload(reminder=current, payload=None)
            self.ntfy_client.cancel(topic=settings.topic, sequence_id=key)
            if now - current.sent_at >= SETTLED_AFTER:
                self.notification_repository.delete_reminder(reminder=current)

        for reminder in sorted(due, key=lambda reminder: reminder.scheduled_at):
            current = held.get(reminder.key)
            if current is not None:
                if current.payload == reminder.payload:
                    continue
                self.notification_repository.delete_reminder(reminder=current)
            sent = self.notification_repository.create_reminder(
                user_id=settings.user_id,
                key=reminder.key,
                scheduled_at=reminder.scheduled_at,
                sent_at=now,
            )
            is_close = reminder.scheduled_at - now < SEND_NOW_WITHIN
            self.ntfy_client.publish(
                topic=settings.topic,
                sequence_id=reminder.key,
                deliver_at=None if is_close else reminder.scheduled_at,
                **reminder.payload,
            )
            self.notification_repository.set_payload(reminder=sent, payload=reminder.payload)

    def _due_reminders(
        self,
        settings: NotificationSettings,
        delivered: set[str],
        *,
        now: datetime,
    ) -> list[DueReminder]:
        """Every reminder of the window. A new kind of timed thing is one more list here."""
        user = self.user_repository.get_by_id(settings.user_id)
        if user is None:
            return []
        zone = ZoneInfo(user.timezone)
        until = now + REMINDER_WINDOW
        reminders = [
            *self._task_reminders(settings, delivered, zone=zone, now=now, until=until),
            *self._block_reminders(settings, zone=zone, now=now, until=until),
            *self._meal_reminders(settings, zone=zone, now=now, until=until),
        ]
        return [reminder for reminder in reminders if now < reminder.scheduled_at <= until]

    def _task_reminders(
        self,
        settings: NotificationSettings,
        delivered: set[str],
        *,
        zone: ZoneInfo,
        now: datetime,
        until: datetime,
    ) -> list[DueReminder]:
        if settings.task_reminder_minutes is None:
            return []
        lead = timedelta(minutes=settings.task_reminder_minutes)
        tasks = self.task_repository.list_timed_pending(
            user_id=settings.user_id,
            from_date=now.astimezone(zone).date(),
            to_date=(until + lead).astimezone(zone).date(),
        )
        reminders = []
        for task in tasks:
            starts_at = _instant(task.scheduled_date, task.start_time, zone)
            is_late = starts_at - lead <= now
            if is_late and _key("task", task.id, starts_at, lead) not in delivered:
                # Planned or moved too late for the lead, so its start is announced instead.
                task_lead = timedelta(0)
            else:
                task_lead = lead
            reminders.append(
                _reminder(
                    settings,
                    kind="task",
                    ref_id=task.id,
                    starts_at=starts_at,
                    lead=task_lead,
                    title=task.title,
                    message=(
                        f"{_lead_text(task_lead)} · {_time_range(task.start_time, task.end_time)}"
                    ),
                    path="/today",
                )
            )
        return reminders

    def _block_reminders(
        self,
        settings: NotificationSettings,
        *,
        zone: ZoneInfo,
        now: datetime,
        until: datetime,
    ) -> list[DueReminder]:
        days = _local_dates(now, until, zone)
        return [
            _reminder(
                settings,
                kind="block",
                ref_id=block.id,
                starts_at=_instant(day, block.start_time, zone),
                title=block.title,
                message=_start_message(block.start_time, block.duration_minutes),
                path="/week",
            )
            for block in self.block_repository.list_for_user(user_id=settings.user_id)
            if block.notify
            for day in days
            if day.isoweekday() in block.byweekday
        ]

    def _meal_reminders(
        self,
        settings: NotificationSettings,
        *,
        zone: ZoneInfo,
        now: datetime,
        until: datetime,
    ) -> list[DueReminder]:
        days = _local_dates(now, until, zone)
        eaten = self.meal_repository.list_eaten(user_id=settings.user_id, dates=days)
        return [
            _reminder(
                settings,
                kind="meal",
                ref_id=meal.id,
                starts_at=_instant(day, meal.start_time, zone),
                title=meal.title,
                message=_start_message(meal.start_time, meal.duration_minutes),
                # The day it was for, even when it is tapped after midnight.
                path=f"/nutrition?date={day.isoformat()}",
                priority=MEAL_PRIORITY,
            )
            for meal in self.meal_repository.list_for_user(user_id=settings.user_id)
            if meal.notify
            for day in days
            if is_planned(meal, day) and (meal.id, day) not in eaten
        ]


def _reminder(
    settings: NotificationSettings,
    *,
    kind: str,
    ref_id: int,
    starts_at: datetime,
    lead: timedelta = timedelta(0),
    title: str,
    message: str,
    path: str,
    priority: int = ALARM_PRIORITY,
) -> DueReminder:
    return DueReminder(
        key=_key(kind, ref_id, starts_at, lead),
        scheduled_at=starts_at - lead,
        payload={
            "title": title[:TITLE_LIMIT],
            "message": message,
            "priority": priority,
            "click": f"{settings.app_url}{path}" if settings.app_url is not None else None,
        },
    )


def _key(kind: str, ref_id: int, starts_at: datetime, lead: timedelta) -> str:
    # The start and the lead are part of the key: a moved reminder is a new message, because the
    # ntfy app shows a message whose sequence ID it already displays without a sound.
    return f"{kind}-{ref_id}-{starts_at:%Y%m%d%H%M%S}-{_minutes(lead)}"


def _instant(day: date, start_time: time, zone: ZoneInfo) -> datetime:
    return datetime.combine(day, start_time, tzinfo=zone).astimezone(UTC)


def _local_dates(start: datetime, end: datetime, zone: ZoneInfo) -> list[date]:
    first = start.astimezone(zone).date()
    last = end.astimezone(zone).date()
    return [first + timedelta(days=offset) for offset in range((last - first).days + 1)]


def _add_minutes(value: time, minutes: int) -> time:
    return (datetime.combine(date.min, value) + timedelta(minutes=minutes)).time()


def _start_message(start_time: time, duration_minutes: int) -> str:
    return f"Now · {_time_range(start_time, _add_minutes(start_time, duration_minutes))}"


def _time_range(start_time: time, end_time: time | None) -> str:
    start = start_time.strftime("%H:%M")
    return start if end_time is None else f"{start}–{end_time:%H:%M}"


def _minutes(value: timedelta) -> int:
    return value // timedelta(minutes=1)


def _lead_text(lead: timedelta) -> str:
    minutes = _minutes(lead)
    if minutes == 0:
        return "Now"
    if minutes == 60:
        return "In 1 hour"
    return f"In {minutes} minutes" if minutes > 1 else "In 1 minute"
