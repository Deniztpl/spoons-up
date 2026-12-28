import logging
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from zoneinfo import ZoneInfo

from sqlalchemy.orm import Session

from app.core.config.app import settings
from app.core.database import SessionLocal
from app.core.ntfy import get_ntfy_client
from app.repositories.areas import AreaRepository
from app.repositories.blocks import BlockRepository
from app.repositories.goals import GoalRepository
from app.repositories.habits import HabitRepository
from app.repositories.meals import MealRepository
from app.repositories.notifications import NotificationRepository
from app.repositories.period_results import PeriodResultRepository
from app.repositories.tasks import TaskRepository
from app.repositories.users import UserRepository
from app.services.reminders import ReminderService
from app.services.results import ResultsService
from app.services.tasks import TASK_GENERATION_DAYS, TaskService

logger = logging.getLogger(__name__)


@dataclass(frozen=True, slots=True)
class HourlyJobResult:
    processed_users: int
    frozen_users: int
    notified_users: int


def run_daily_task_generation(
    session: Session,
    *,
    now: datetime | None = None,
) -> int:
    observed_at = now or datetime.now(UTC)
    user_repository = UserRepository(session)
    task_service = TaskService(
        session,
        TaskRepository(session),
        GoalRepository(session),
        user_repository,
    )

    with session.begin():
        users = user_repository.list_seen_since(
            seen_since=observed_at - timedelta(days=settings.active_user_days),
        )
        for user in users:
            today = observed_at.astimezone(ZoneInfo(user.timezone)).date()
            task_service.add_tasks(
                user_id=user.id,
                from_date=today,
                to_date=today + timedelta(days=TASK_GENERATION_DAYS - 1),
            )

    return len(users)


def run_results_freeze(
    session: Session,
    *,
    now: datetime | None = None,
) -> int:
    observed_at = now or datetime.now(UTC)
    user_repository = UserRepository(session)
    results_service = ResultsService(
        session,
        AreaRepository(session),
        GoalRepository(session),
        HabitRepository(session),
        PeriodResultRepository(session),
        TaskRepository(session),
        user_repository,
    )

    with session.begin():
        users = user_repository.list_seen_since(
            seen_since=observed_at - timedelta(days=settings.active_user_days),
        )
        for user in users:
            results_service.freeze_closed_weeks(
                user=user,
                today=observed_at.astimezone(ZoneInfo(user.timezone)).date(),
            )

    return len(users)


def run_reminder_sync(
    session: Session,
    *,
    now: datetime | None = None,
) -> int:
    """Hands ntfy the reminders that have come into the window, and any an earlier sync left. One
    user's failure does not stop the others."""
    observed_at = now or datetime.now(UTC)
    notification_repository = NotificationRepository(session)
    reminder_service = ReminderService(
        session,
        notification_repository,
        UserRepository(session),
        TaskRepository(session),
        BlockRepository(session),
        MealRepository(session),
        get_ntfy_client(),
    )

    with session.begin():
        user_ids = notification_repository.list_user_ids(
            seen_since=observed_at - timedelta(days=settings.active_user_days),
        )
    for user_id in user_ids:
        try:
            reminder_service.sync(user_id=user_id, now=observed_at)
        except Exception:
            logger.exception("Reminders were not synced by the hourly job")

    return len(user_ids)


def run_hourly_job(
    session: Session,
    *,
    now: datetime | None = None,
) -> HourlyJobResult:
    observed_at = now or datetime.now(UTC)
    processed_users = run_daily_task_generation(session, now=observed_at)
    frozen_users = run_results_freeze(session, now=observed_at)
    try:
        notified_users = run_reminder_sync(session, now=observed_at)
    except Exception:
        # Reminders never fail the job: cron-job.org disables one that keeps failing, and task
        # generation would stop with it.
        logger.exception("The hourly job could not sync reminders")
        notified_users = 0
    return HourlyJobResult(
        processed_users=processed_users,
        frozen_users=frozen_users,
        notified_users=notified_users,
    )


def main() -> None:
    with SessionLocal() as session:
        result = run_hourly_job(session)
    print(f"Daily task generation processed {result.processed_users} users")
    print(f"Results freeze processed {result.frozen_users} users")
    print(f"Reminder sync processed {result.notified_users} users")


if __name__ == "__main__":
    main()
