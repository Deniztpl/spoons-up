import logging
from collections.abc import Iterator
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from datetime import UTC, date, datetime, time, timedelta
from threading import Event

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine, select, update
from sqlalchemy.orm import Session
from starlette.types import Message as AsgiMessage
from starlette.types import Receive, Scope, Send

from app.api.deps import reminders as reminders_dependency_module
from app.core.config.app import settings
from app.core.ntfy import NtfyError
from app.jobs import daily as daily_job_module
from app.main import app
from app.models import (
    Area,
    Block,
    Goal,
    Meal,
    MealEntry,
    NotificationSettings,
    Reminder,
    Task,
    TaskStatus,
    User,
)
from app.repositories.blocks import BlockRepository
from app.repositories.meals import MealRepository
from app.repositories.notifications import NotificationRepository
from app.repositories.tasks import TaskRepository
from app.repositories.users import UserRepository
from app.services import areas as areas_module
from app.services import goals as goals_module
from app.services import meals as meals_module
from app.services import reminders as reminders_module
from app.services import tasks as tasks_module
from app.services.reminders import ReminderService
from tests.fake_ntfy import FakeNtfy, Message

pytestmark = pytest.mark.integration

# Thursday 15:00 in Istanbul.
NOW = datetime(2026, 9, 24, 12, tzinfo=UTC)
TODAY = date(2026, 9, 24)
TOMORROW = date(2026, 9, 25)
EVERY_DAY = [1, 2, 3, 4, 5, 6, 7]


@pytest.fixture(autouse=True)
def readable_logs(monkeypatch: pytest.MonkeyPatch) -> None:
    # Alembic's logging setup, run by the database fixture, disables the loggers it finds.
    for module in (daily_job_module, reminders_dependency_module, reminders_module):
        monkeypatch.setattr(module.logger, "disabled", False)


def test_sync_hands_over_the_next_day_of_tasks_and_blocks(
    client: TestClient,
    db_session: Session,
    ntfy: FakeNtfy,
) -> None:
    register(client, "reminders@example.com")
    with db_session.begin():
        user = get_user(db_session, "reminders@example.com")
        add_settings(db_session, user, app_url="https://app.example")
        db_session.add_all(
            [
                build_task(user, "Music", TODAY, time(20), time(21, 30)),
                build_task(user, "Dentist", TOMORROW, time(9)),
                # Its reminder comes exactly 24 hours from now.
                build_task(user, "Edge", TOMORROW, time(15, 5)),
                build_task(user, "Already started", TODAY, time(14)),
                build_task(user, "After the window", TOMORROW, time(15, 6)),
                build_task(user, "Any time", TODAY),
                build_task(user, "Finished", TODAY, time(18), status=TaskStatus.DONE),
                build_task(user, "Skipped", TODAY, time(18), status=TaskStatus.SKIPPED),
                build_task(user, "Deleted", TODAY, time(18), status=TaskStatus.DELETED),
                build_block(user, "Sleep", EVERY_DAY, time(23, 30), 480),
                build_block(user, "Office", [5], time(9), 540, notify=False),
                build_block(user, "Other day", [6], time(9), 60),
            ]
        )

    sync(db_session, ntfy, user)

    music, sleep, dentist, edge = ntfy.published
    assert music == Message(
        topic="spoons-up-1",
        title="Music",
        message="In 5 minutes · 20:00–21:30",
        priority=5,
        click="https://app.example/today",
        sequence_id=f"task-{task_id(db_session, 'Music')}-20260924170000-5",
        deliver_at=datetime(2026, 9, 24, 16, 55, tzinfo=UTC),
    )
    assert (sleep.title, sleep.message, sleep.priority, sleep.click) == (
        "Sleep",
        "Now · 23:30–07:30",
        5,
        "https://app.example/week",
    )
    assert sleep.deliver_at == datetime(2026, 9, 24, 20, 30, tzinfo=UTC)
    assert (dentist.title, dentist.message) == ("Dentist", "In 5 minutes · 09:00")
    assert (edge.title, edge.deliver_at) == ("Edge", NOW + timedelta(hours=24))
    assert [reminder.key for reminder in list_reminders(db_session, user)] == [
        message.sequence_id for message in ntfy.published
    ]


def test_sync_sends_only_what_changed(
    client: TestClient,
    db_session: Session,
    ntfy: FakeNtfy,
) -> None:
    register(client, "reminder-changes@example.com")
    with db_session.begin():
        user = get_user(db_session, "reminder-changes@example.com")
        add_settings(db_session, user)
        renamed = build_task(user, "Old name", TODAY, time(18), time(19))
        moved = build_task(user, "Moved", TODAY, time(19))
        finished = build_task(user, "Finished", TODAY, time(20))
        unplanned = build_task(user, "Unplanned", TODAY, time(21))
        block = build_block(user, "Sleep", EVERY_DAY, time(23, 30), 480)
        db_session.add_all([renamed, moved, finished, unplanned, block])
    sync(db_session, ntfy, user)
    first_keys = [message.sequence_id for message in ntfy.published]
    assert len(first_keys) == 5
    ntfy.published.clear()

    sync(db_session, ntfy, user)
    assert ntfy.published == []
    assert ntfy.cancelled == []

    # A bulk write, as renaming a goal does: the session still holds the old title.
    with db_session.begin():
        db_session.execute(
            update(Task)
            .where(Task.id == renamed.id)
            .values(title="New name")
            .execution_options(synchronize_session=False)
        )
        moved.start_time = time(19, 30)
        finished.status = TaskStatus.DONE.value
        unplanned.scheduled_date = date(2026, 10, 1)
        block.notify = False
    sync(db_session, ntfy, user)

    assert ntfy.cancelled == [first_keys[1], first_keys[2], first_keys[3], first_keys[4]]
    assert [(message.title, message.sequence_id) for message in ntfy.published] == [
        ("New name", first_keys[0]),
        ("Moved", f"task-{moved.id}-20260924163000-5"),
    ]
    assert [message.title for message in ntfy.held.values()] == ["New name", "Moved"]


def test_past_reminders_are_forgotten_without_a_message(
    client: TestClient,
    db_session: Session,
    ntfy: FakeNtfy,
) -> None:
    register(client, "reminder-past@example.com")
    with db_session.begin():
        user = get_user(db_session, "reminder-past@example.com")
        add_settings(db_session, user)
        db_session.add(build_block(user, "Sleep", EVERY_DAY, time(23, 30), 480))
    sync(db_session, ntfy, user)

    # An hourly run after the block has started: tonight's is gone, tomorrow's comes in.
    sync(db_session, ntfy, user, now=NOW + timedelta(hours=10))

    assert ntfy.cancelled == []
    assert [message.deliver_at for message in ntfy.published] == [
        datetime(2026, 9, 24, 20, 30, tzinfo=UTC),
        datetime(2026, 9, 25, 20, 30, tzinfo=UTC),
    ]
    assert len(list_reminders(db_session, user)) == 1


def test_sync_continues_where_a_failure_stopped_it(
    client: TestClient,
    db_session: Session,
    ntfy: FakeNtfy,
    caplog: pytest.LogCaptureFixture,
) -> None:
    register(client, "reminder-failure@example.com")
    with db_session.begin():
        user = get_user(db_session, "reminder-failure@example.com")
        user_settings = add_settings(db_session, user)
        db_session.add_all(
            [
                build_task(user, "First", TODAY, time(18)),
                build_task(user, "Second", TODAY, time(19)),
                build_task(user, "Third", TODAY, time(20)),
            ]
        )
    ntfy.accepts = 1

    with caplog.at_level(logging.WARNING):
        sync(db_session, ntfy, user)

    assert [message.title for message in ntfy.published] == ["First"]
    assert user_settings.failed_at == NOW
    assert "ntfy answered 429" in caplog.text
    assert user_settings.topic not in caplog.text

    ntfy.accepts = None
    sync(db_session, ntfy, user, now=NOW + timedelta(hours=1))

    assert [message.title for message in ntfy.published] == ["First", "Second", "Third"]
    assert user_settings.failed_at is None


def test_a_cancel_that_failed_is_tried_again(
    client: TestClient,
    db_session: Session,
    ntfy: FakeNtfy,
) -> None:
    register(client, "reminder-cancel@example.com")
    with db_session.begin():
        user = get_user(db_session, "reminder-cancel@example.com")
        user_settings = add_settings(db_session, user)
        db_session.add(build_task(user, "Music", TODAY, time(20)))
    sync(db_session, ntfy, user)
    with db_session.begin():
        user_settings.enabled = False

    ntfy.accepts = 0
    sync(db_session, ntfy, user)
    assert len(ntfy.held) == 1

    ntfy.accepts = None
    sync(db_session, ntfy, user, now=NOW + timedelta(minutes=1))
    assert ntfy.held == {}
    assert list_reminders(db_session, user) == []


def test_a_request_whose_answer_was_lost_is_made_again(
    client: TestClient,
    db_session: Session,
    ntfy: FakeNtfy,
) -> None:
    register(client, "reminder-lost-answer@example.com")
    with db_session.begin():
        user = get_user(db_session, "reminder-lost-answer@example.com")
        add_settings(db_session, user)
        task = build_task(user, "Music", TODAY, time(20))
        db_session.add(task)

    def sync_after(minutes: int, status: TaskStatus) -> list[str]:
        with db_session.begin():
            task.status = status.value
        sync(db_session, ntfy, user, now=NOW + timedelta(minutes=minutes))
        return [message.title for message in ntfy.held.values()]

    # ntfy holds the message, though it never said so: finishing the task still cancels it.
    ntfy.loses_answers = True
    assert sync_after(0, TaskStatus.PENDING) == ["Music"]
    ntfy.loses_answers = False
    assert sync_after(1, TaskStatus.DONE) == []

    # ntfy dropped the message, though it never said so: reopening the task brings it back.
    assert sync_after(2, TaskStatus.PENDING) == ["Music"]
    ntfy.loses_answers = True
    assert sync_after(3, TaskStatus.DONE) == []
    ntfy.loses_answers = False
    assert sync_after(4, TaskStatus.PENDING) == ["Music"]


def test_a_cancel_soon_after_its_message_is_repeated(
    client: TestClient,
    db_session: Session,
    ntfy: FakeNtfy,
) -> None:
    register(client, "reminder-quick-cancel@example.com")
    with db_session.begin():
        user = get_user(db_session, "reminder-quick-cancel@example.com")
        user_settings = add_settings(db_session, user)
        db_session.add(build_task(user, "Music", TODAY, time(20)))
    sync(db_session, ntfy, user)
    [sent] = ntfy.published
    with db_session.begin():
        user_settings.enabled = False

    # ntfy.sh may not have stored the message yet, and then the cancel finds nothing.
    sync(db_session, ntfy, user, now=NOW + timedelta(seconds=1))
    assert ntfy.cancelled == [sent.sequence_id]
    sync(db_session, ntfy, user, now=NOW + timedelta(minutes=1))
    assert ntfy.cancelled == [sent.sequence_id, sent.sequence_id]
    sync(db_session, ntfy, user, now=NOW + timedelta(minutes=2))
    assert len(ntfy.cancelled) == 2


def test_a_write_that_waited_for_a_failed_sync_leaves_ntfy_alone(
    client: TestClient,
    db_session: Session,
    ntfy: FakeNtfy,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    freeze_time(monkeypatch)
    headers = register(client, "reminder-pause@example.com")
    with db_session.begin():
        user = get_user(db_session, "reminder-pause@example.com")
        user_settings = add_settings(db_session, user)
    task: dict[str, object] = {"scheduled_date": "2026-09-24", "start_time": "18:00"}
    ntfy.accepts = 0
    post(client, headers, "tasks", {**task, "title": "Call"})
    ntfy.accepts = None

    # The clock stands still, so this one arrived before ntfy failed.
    post(client, headers, "tasks", {**task, "title": "Mail"})
    assert ntfy.published == []
    assert user_settings.failed_at == NOW

    # The next one sends what both left behind.
    sync(db_session, ntfy, user, now=NOW + timedelta(seconds=1), is_after_write=True)
    assert [message.title for message in ntfy.published] == ["Call", "Mail"]

    # A change of the settings and the hourly job try even when they waited.
    with db_session.begin():
        user_settings.failed_at = NOW + timedelta(minutes=1)
        db_session.add(build_task(user, "Gym", TODAY, time(19)))
    sync(db_session, ntfy, user, now=NOW + timedelta(seconds=2))
    assert [message.title for message in ntfy.published] == ["Call", "Mail", "Gym"]
    assert user_settings.failed_at is None


def test_two_syncs_of_a_user_take_turns(migrated_database: Engine, ntfy: FakeNtfy) -> None:
    with (
        user_for_every_connection(migrated_database) as user,
        ThreadPoolExecutor(max_workers=1) as executor,
    ):
        with Session(migrated_database) as session, session.begin():
            NotificationRepository(session).get_settings_and_lock(user_id=user.id)
            other_sync = executor.submit(sync_on_its_own_connection, migrated_database, ntfy, user)
            with pytest.raises(TimeoutError):
                other_sync.result(timeout=0.3)
            assert ntfy.published == []
        other_sync.result(timeout=10)

    assert [message.title for message in ntfy.published] == ["Sleep"]


def test_the_timeouts_of_waiting_writes_do_not_add_up(migrated_database: Engine) -> None:
    attempts: list[str] = []
    is_trying, gives_up = Event(), Event()

    class UnreachableNtfy(FakeNtfy):
        def publish(self, *, title: str, **_message: object) -> None:
            attempts.append(title)
            is_trying.set()
            gives_up.wait(timeout=10)
            raise NtfyError("ntfy could not be reached: ReadTimeout")

    ntfy = UnreachableNtfy()
    with (
        user_for_every_connection(migrated_database) as user,
        ThreadPoolExecutor(max_workers=3) as executor,
    ):
        first = executor.submit(sync_on_its_own_connection, migrated_database, ntfy, user)
        assert is_trying.wait(timeout=10)
        waiting = [
            executor.submit(sync_on_its_own_connection, migrated_database, ntfy, user)
            for _ in range(2)
        ]
        with pytest.raises(TimeoutError):
            waiting[0].result(timeout=0.3)
        gives_up.set()
        for write in (first, *waiting):
            write.result(timeout=10)

    assert attempts == ["Sleep"]


def test_a_reminder_due_within_seconds_is_sent_at_once(
    client: TestClient,
    db_session: Session,
    ntfy: FakeNtfy,
) -> None:
    register(client, "reminder-soon@example.com")
    with db_session.begin():
        user = get_user(db_session, "reminder-soon@example.com")
        add_settings(db_session, user)
        db_session.add(build_block(user, "Core", EVERY_DAY, time(15, 1), 10))

    # ntfy does not hold a message for less than 10 seconds.
    sync(db_session, ntfy, user, now=NOW + timedelta(seconds=45))
    sync(db_session, ntfy, user, now=NOW + timedelta(seconds=50))

    [sent] = ntfy.published
    assert (sent.title, sent.deliver_at) == ("Core", None)


@pytest.mark.parametrize(
    ("minutes", "expected"),
    [
        (0, ("Now · 20:00", datetime(2026, 9, 24, 17, tzinfo=UTC))),
        (1, ("In 1 minute · 20:00", datetime(2026, 9, 24, 16, 59, tzinfo=UTC))),
        (60, ("In 1 hour · 20:00", datetime(2026, 9, 24, 16, tzinfo=UTC))),
        (None, None),
    ],
)
def test_the_lead_moves_task_reminders_only(
    client: TestClient,
    db_session: Session,
    ntfy: FakeNtfy,
    minutes: int | None,
    expected: tuple[str, datetime] | None,
) -> None:
    register(client, "reminder-lead@example.com")
    with db_session.begin():
        user = get_user(db_session, "reminder-lead@example.com")
        add_settings(db_session, user, task_reminder_minutes=minutes)
        db_session.add(build_task(user, "Music", TODAY, time(20)))
        db_session.add(build_block(user, "Sleep", EVERY_DAY, time(23, 30), 480))

    sync(db_session, ntfy, user)

    sent = {message.title: (message.message, message.deliver_at) for message in ntfy.published}
    assert sent.get("Music") == expected
    assert sent["Sleep"] == ("Now · 23:30–07:30", datetime(2026, 9, 24, 20, 30, tzinfo=UTC))


def test_a_task_planned_too_late_for_its_reminder_is_announced_at_its_start(
    client: TestClient,
    db_session: Session,
    ntfy: FakeNtfy,
) -> None:
    register(client, "reminder-late@example.com")
    with db_session.begin():
        user = get_user(db_session, "reminder-late@example.com")
        user_settings = add_settings(db_session, user)
        db_session.add(build_task(user, "Music", TODAY, time(15, 10)))
    # 15:00: the reminder comes at 15:05.
    sync(db_session, ntfy, user)
    assert held_titles(ntfy) == [("Music", "In 5 minutes · 15:10")]

    # 15:07: that one has been delivered, and a task is planned for 15:09.
    with db_session.begin():
        db_session.add(build_task(user, "Call", TODAY, time(15, 9), time(15, 30)))
    ntfy.published.clear()
    sync(db_session, ntfy, user, now=NOW + timedelta(minutes=7))

    [call] = ntfy.published
    assert (call.title, call.message) == ("Call", "Now · 15:09–15:30")
    assert call.deliver_at == NOW + timedelta(minutes=9)

    # A longer lead whose time has already passed announces the start as well.
    with db_session.begin():
        user_settings.task_reminder_minutes = 30
        db_session.add(build_task(user, "Dentist", TODAY, time(15, 20)))
    ntfy.published.clear()
    sync(db_session, ntfy, user, now=NOW + timedelta(minutes=8))
    assert [(message.title, message.message) for message in ntfy.published] == [
        ("Music", "Now · 15:10"),
        ("Dentist", "Now · 15:20"),
    ]


def test_a_task_put_off_by_its_lead_at_its_start_rings_again(
    client: TestClient,
    db_session: Session,
    ntfy: FakeNtfy,
) -> None:
    register(client, "reminder-put-off@example.com")
    with db_session.begin():
        user = get_user(db_session, "reminder-put-off@example.com")
        add_settings(db_session, user)
        call = build_task(user, "Call", TODAY, time(15, 3))
        db_session.add(call)
    sync(db_session, ntfy, user)
    assert [message.message for message in ntfy.published] == ["Now · 15:03"]

    # It rings at 15:03, and "in five minutes" puts its reminder at that same minute.
    with db_session.begin():
        call.start_time = time(15, 8)
    sync(db_session, ntfy, user, now=NOW + timedelta(minutes=3, seconds=20))

    assert [message.message for message in ntfy.published] == ["Now · 15:03", "Now · 15:08"]


def test_a_task_whose_reminder_ntfy_refused_is_announced_at_its_start(
    client: TestClient,
    db_session: Session,
    ntfy: FakeNtfy,
) -> None:
    register(client, "reminder-refused@example.com")
    with db_session.begin():
        user = get_user(db_session, "reminder-refused@example.com")
        add_settings(db_session, user)
        db_session.add(build_task(user, "Music", TODAY, time(15, 10)))
    ntfy.accepts = 0
    sync(db_session, ntfy, user)
    ntfy.accepts = None

    # The time of its reminder has passed meanwhile.
    sync(db_session, ntfy, user, now=NOW + timedelta(minutes=7))

    assert [message.message for message in ntfy.published] == ["Now · 15:10"]


def test_the_window_reads_the_days_of_the_user_s_timezone(
    client: TestClient,
    db_session: Session,
    ntfy: FakeNtfy,
) -> None:
    register(client, "reminder-new-york@example.com", timezone="America/New_York")
    with db_session.begin():
        user = get_user(db_session, "reminder-new-york@example.com")
        add_settings(db_session, user)
        db_session.add_all(
            [
                build_task(user, "Tonight", TODAY, time(23, 59)),
                # The day after the window's last, with a reminder still inside it.
                build_task(user, "After midnight", date(2026, 9, 26), time(0, 1)),
            ]
        )

    # Thursday 23:57 in New York, already Friday in UTC.
    sync(db_session, ntfy, user, now=datetime(2026, 9, 25, 3, 57, tzinfo=UTC))

    assert [(message.title, message.deliver_at) for message in ntfy.published] == [
        ("Tonight", datetime(2026, 9, 25, 3, 59, tzinfo=UTC)),
        ("After midnight", datetime(2026, 9, 26, 3, 56, tzinfo=UTC)),
    ]


def test_a_title_ntfy_would_refuse_is_shortened(
    client: TestClient,
    db_session: Session,
    ntfy: FakeNtfy,
) -> None:
    register(client, "reminder-title@example.com")
    with db_session.begin():
        user = get_user(db_session, "reminder-title@example.com")
        add_settings(db_session, user)
        # ntfy takes a title of up to 1,024 bytes.
        db_session.add(build_task(user, "ü" * 600, TODAY, time(20)))

    sync(db_session, ntfy, user)

    assert [message.title for message in ntfy.published] == ["ü" * 200]


def test_a_reminder_keeps_its_local_time_when_the_clocks_change(
    client: TestClient,
    db_session: Session,
    ntfy: FakeNtfy,
) -> None:
    register(client, "reminder-clocks@example.com", timezone="Europe/Berlin")
    with db_session.begin():
        user = get_user(db_session, "reminder-clocks@example.com")
        add_settings(db_session, user)
        db_session.add(build_block(user, "Run", EVERY_DAY, time(7), 60))

    # Germany leaves summer time in the night to Sunday 2026-10-25.
    sync(db_session, ntfy, user, now=datetime(2026, 10, 24, 4, tzinfo=UTC))
    sync(db_session, ntfy, user, now=datetime(2026, 10, 24, 10, tzinfo=UTC))

    assert [message.deliver_at for message in ntfy.published] == [
        datetime(2026, 10, 24, 5, tzinfo=UTC),
        datetime(2026, 10, 25, 6, tzinfo=UTC),
    ]


def test_tasks_of_an_archived_area_and_of_other_users_send_nothing(
    client: TestClient,
    db_session: Session,
    ntfy: FakeNtfy,
) -> None:
    register(client, "reminder-owner@example.com")
    register(client, "reminder-stranger@example.com")
    with db_session.begin():
        user = get_user(db_session, "reminder-owner@example.com")
        stranger = get_user(db_session, "reminder-stranger@example.com")
        add_settings(db_session, user)
        area = Area(user_id=user.id, name="Music", color="GREEN", archived_at=NOW)
        db_session.add(area)
        db_session.flush()
        goal = Goal(user_id=user.id, area_id=area.id, title="Beats")
        db_session.add(goal)
        db_session.flush()
        archived = build_task(user, "Beats", TODAY, time(20), time(21), goal_id=goal.id)
        db_session.add_all([archived, build_task(stranger, "Private", TODAY, time(20))])

    sync(db_session, ntfy, user)
    sync(db_session, ntfy, stranger)

    assert ntfy.published == []


def test_meals_notify_until_they_are_eaten_and_open_their_own_day(
    client: TestClient,
    db_session: Session,
    ntfy: FakeNtfy,
) -> None:
    register(client, "reminder-meals@example.com")
    with db_session.begin():
        user = get_user(db_session, "reminder-meals@example.com")
        add_settings(db_session, user, app_url="https://app.example")
        dinner = build_meal(user, "Dinner", EVERY_DAY, time(19, 30))
        eaten = build_meal(user, "Early dinner", [4], time(18))
        db_session.add_all(
            [
                dinner,
                eaten,
                build_meal(user, "Silent", EVERY_DAY, time(20), notify=False),
                # Hidden from Week, which says nothing about its notification.
                build_meal(user, "Snack", [5], time(11), show_on_calendar=False),
                build_meal(user, "Other day", [6], time(11)),
            ]
        )
        db_session.flush()
        db_session.add(MealEntry(meal_id=eaten.id, date=TODAY))
        # Yesterday's entry does not silence today's meal.
        db_session.add(MealEntry(meal_id=dinner.id, date=TODAY - timedelta(days=1)))
        dinner_id = dinner.id

    sync(db_session, ntfy, user)

    first, snack = ntfy.published
    assert first == Message(
        topic="spoons-up-1",
        title="Dinner",
        message="Now · 19:30–20:00",
        # High, so it is delivered at once, but not the priority that can ring on.
        priority=4,
        click="https://app.example/nutrition?date=2026-09-24",
        sequence_id=f"meal-{dinner_id}-20260924163000-0",
        deliver_at=datetime(2026, 9, 24, 16, 30, tzinfo=UTC),
    )
    assert (snack.title, snack.click) == ("Snack", "https://app.example/nutrition?date=2026-09-25")

    with db_session.begin():
        db_session.add(MealEntry(meal_id=dinner_id, date=TODAY))
    sync(db_session, ntfy, user)
    assert ntfy.cancelled == [f"meal-{dinner_id}-20260924163000-0"]


def test_a_write_syncs_its_reminders_before_it_answers(
    client: TestClient,
    db_session: Session,
    ntfy: FakeNtfy,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    freeze_time(monkeypatch)
    headers = register(client, "reminder-writes@example.com")
    with db_session.begin():
        add_settings(db_session, get_user(db_session, "reminder-writes@example.com"))
    area = post(client, headers, "areas", {"name": "Music"})
    goal = post(client, headers, "goals", {"area_id": area["id"], "title": "Beats"})
    assert ntfy.published == []

    # A rule fills Thursday and Friday.
    rule = post(
        client,
        headers,
        f"goals/{goal['id']}/rules",
        {"byweekday": [4, 5], "start_time": "14:30", "duration_minutes": 60},
    )
    assert held_titles(ntfy) == [("Beats", "In 5 minutes · 14:30–15:30")]
    client.patch(f"/api/v1/goals/{goal['id']}", json={"title": "Mixes"}, headers=headers)
    assert held_titles(ntfy) == [("Mixes", "In 5 minutes · 14:30–15:30")]
    client.patch(f"/api/v1/rules/{rule['id']}", json={"start_time": "14:00"}, headers=headers)
    assert held_titles(ntfy) == [("Mixes", "In 5 minutes · 14:00–15:00")]
    client.post(f"/api/v1/areas/{area['id']}/archive", json={"archived": True}, headers=headers)
    assert held_titles(ntfy) == []

    task = post(
        client,
        headers,
        "tasks",
        {"title": "Call", "scheduled_date": "2026-09-24", "start_time": "18:00"},
    )
    assert held_titles(ntfy) == [("Call", "In 5 minutes · 18:00")]
    client.post(f"/api/v1/tasks/{task['id']}/check", headers=headers)
    assert held_titles(ntfy) == []
    client.delete(f"/api/v1/tasks/{task['id']}/check", headers=headers)
    assert held_titles(ntfy) == [("Call", "In 5 minutes · 18:00")]
    client.delete(f"/api/v1/tasks/{task['id']}", headers=headers)
    assert held_titles(ntfy) == []

    block = post(
        client,
        headers,
        "blocks",
        {"title": "Sleep", "byweekday": [4], "start_time": "23:30", "duration_minutes": 480},
    )
    assert block["notify"] is True
    assert held_titles(ntfy) == [("Sleep", "Now · 23:30–07:30")]
    client.patch(f"/api/v1/blocks/{block['id']}", json={"notify": False}, headers=headers)
    assert held_titles(ntfy) == []
    client.patch(f"/api/v1/blocks/{block['id']}", json={"notify": True}, headers=headers)
    client.delete(f"/api/v1/blocks/{block['id']}", headers=headers)
    assert held_titles(ntfy) == []

    meal = post(
        client,
        headers,
        "meals",
        {"title": "Dinner", "byweekday": [4], "start_time": "19:30", "duration_minutes": 30},
    )
    assert held_titles(ntfy) == [("Dinner", "Now · 19:30–20:00")]
    post(client, headers, f"meals/{meal['id']}/check", {"date": "2026-09-24"})
    assert held_titles(ntfy) == []
    client.delete(
        f"/api/v1/meals/{meal['id']}/check",
        params={"date": "2026-09-24"},
        headers=headers,
    )
    client.patch(f"/api/v1/meals/{meal['id']}", json={"start_time": "20:00"}, headers=headers)
    assert held_titles(ntfy) == [("Dinner", "Now · 20:00–20:30")]
    client.delete(f"/api/v1/meals/{meal['id']}", headers=headers)
    assert held_titles(ntfy) == []


def test_ntfy_is_told_before_the_response_starts(
    client: TestClient,
    db_session: Session,
    ntfy: FakeNtfy,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    freeze_time(monkeypatch)
    headers = register(client, "reminder-order@example.com")
    with db_session.begin():
        add_settings(db_session, get_user(db_session, "reminder-order@example.com"))
    published_at_response: list[int] = []

    async def watched_app(scope: Scope, receive: Receive, send: Send) -> None:
        async def watch(message: AsgiMessage) -> None:
            if message["type"] == "http.response.start":
                published_at_response.append(len(ntfy.published))
            await send(message)

        await app(scope, receive, watch)

    # A Vercel Function may stop as soon as it has answered.
    post(
        TestClient(watched_app),
        headers,
        "tasks",
        {"title": "Call", "scheduled_date": "2026-09-24", "start_time": "18:00"},
    )

    assert published_at_response == [1]


def test_reads_and_refused_writes_do_not_sync(
    client: TestClient,
    db_session: Session,
    ntfy: FakeNtfy,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    freeze_time(monkeypatch)
    headers = register(client, "reminder-reads@example.com")
    with db_session.begin():
        user = get_user(db_session, "reminder-reads@example.com")
        add_settings(db_session, user)
        db_session.add(build_task(user, "Music", TODAY, time(20)))

    assert client.get("/api/v1/goals", headers=headers).status_code == 200
    assert client.delete("/api/v1/tasks/999999", headers=headers).status_code == 404
    assert client.post("/api/v1/tasks", json={}, headers=headers).status_code == 422
    assert ntfy.published == []


@pytest.mark.parametrize("is_ntfy_failure", [True, False])
def test_a_failed_sync_never_fails_the_write(
    client: TestClient,
    db_session: Session,
    ntfy: FakeNtfy,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
    is_ntfy_failure: bool,
) -> None:
    freeze_time(monkeypatch)
    headers = register(client, "reminder-write-failure@example.com")
    with db_session.begin():
        add_settings(db_session, get_user(db_session, "reminder-write-failure@example.com"))
    if is_ntfy_failure:
        ntfy.accepts = 0
    else:
        # A fault of our own rather than of ntfy.
        monkeypatch.setattr(ntfy, "publish", None)

    task = post(
        client,
        headers,
        "tasks",
        {"title": "Call", "scheduled_date": "2026-09-24", "start_time": "18:00"},
    )

    assert db_session.get(Task, int(str(task["id"]))) is not None
    assert (
        "Reminders wait for the next sync"
        if is_ntfy_failure
        else "Reminders were not synced after a write"
    ) in caplog.text


def test_the_hourly_job_syncs_recent_users_and_outlives_one_that_fails(
    client: TestClient,
    db_session: Session,
    ntfy: FakeNtfy,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    for name in ("broken", "recent", "dormant", "never-on"):
        register(client, f"job-{name}@example.com")
    with db_session.begin():
        broken = get_user(db_session, "job-broken@example.com")
        recent = get_user(db_session, "job-recent@example.com")
        dormant = get_user(db_session, "job-dormant@example.com")
        never_on = get_user(db_session, "job-never-on@example.com")
        for user in (broken, recent, dormant, never_on):
            user.last_seen_at = NOW - timedelta(days=1)
            db_session.add(build_task(user, user.email, TODAY, time(20)))
        for user in (broken, recent, dormant):
            add_settings(db_session, user, topic=f"spoons-up-{user.email}")
        broken.timezone = "Not/AZone"
        dormant.last_seen_at = NOW - timedelta(days=settings.active_user_days + 1)
    monkeypatch.setattr(daily_job_module, "get_ntfy_client", lambda: ntfy)

    notified_users = daily_job_module.run_reminder_sync(db_session, now=NOW)

    assert notified_users == 2
    assert [message.title for message in ntfy.published] == ["job-recent@example.com"]
    assert "Reminders were not synced by the hourly job" in caplog.text


def test_reminders_never_fail_the_hourly_job(
    db_session: Session,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    def fail() -> None:
        raise RuntimeError("no client")

    monkeypatch.setattr(daily_job_module, "get_ntfy_client", fail)

    assert daily_job_module.run_hourly_job(db_session, now=NOW).notified_users == 0
    assert "The hourly job could not sync reminders" in caplog.text


@contextmanager
def user_for_every_connection(engine: Engine) -> Iterator[User]:
    """A user with a nightly block, really written and then deleted, so that syncs on
    connections of their own see it."""
    with Session(engine, expire_on_commit=False) as session, session.begin():
        user = User(email="reminder-turns@example.com", password_hash="x", timezone="UTC")
        session.add(user)
        session.flush()
        add_settings(session, user)
        session.add(build_block(user, "Sleep", EVERY_DAY, time(23, 30), 480))
    try:
        yield user
    finally:
        with Session(engine) as session, session.begin():
            session.delete(session.get_one(User, user.id))


def sync_on_its_own_connection(engine: Engine, ntfy: FakeNtfy, user: User) -> None:
    with Session(engine) as session:
        # By the real clock, which says who came first.
        sync(session, ntfy, user, now=None, is_after_write=True)


def sync(
    db_session: Session,
    ntfy: FakeNtfy,
    user: User,
    *,
    now: datetime | None = NOW,
    is_after_write: bool = False,
) -> None:
    user_id = user.id
    db_session.rollback()
    ReminderService(
        db_session,
        NotificationRepository(db_session),
        UserRepository(db_session),
        TaskRepository(db_session),
        BlockRepository(db_session),
        MealRepository(db_session),
        ntfy,  # type: ignore[arg-type]
    ).sync(user_id=user_id, now=now, is_after_write=is_after_write)


def freeze_time(monkeypatch: pytest.MonkeyPatch) -> None:
    class FixedDateTime(datetime):
        @classmethod
        def now(cls, tz=None):  # type: ignore[no-untyped-def]
            return NOW if tz is None else NOW.astimezone(tz)

    for module in (areas_module, goals_module, meals_module, reminders_module, tasks_module):
        monkeypatch.setattr(module, "datetime", FixedDateTime)


def register(
    client: TestClient,
    email: str,
    *,
    timezone: str = "Europe/Istanbul",
) -> dict[str, str]:
    response = client.post(
        "/api/v1/auth/register",
        json={"email": email, "password": "password123", "timezone": timezone},
    )
    assert response.status_code == 201
    return {"Authorization": f"Bearer {response.json()['access_token']}"}


def post(
    client: TestClient,
    headers: dict[str, str],
    path: str,
    body: dict[str, object],
) -> dict[str, object]:
    response = client.post(f"/api/v1/{path}", json=body, headers=headers)
    assert response.status_code == 201, response.text
    return response.json()


def get_user(db_session: Session, email: str) -> User:
    user = db_session.scalar(select(User).where(User.email == email))
    assert user is not None
    return user


def task_id(db_session: Session, title: str) -> int:
    with db_session.begin():
        found = db_session.scalar(select(Task.id).where(Task.title == title))
    assert found is not None
    return found


def list_reminders(db_session: Session, user: User) -> list[Reminder]:
    with db_session.begin():
        return list(
            db_session.scalars(
                select(Reminder)
                .where(Reminder.user_id == user.id)
                .order_by(Reminder.scheduled_at, Reminder.id)
            )
        )


def held_titles(ntfy: FakeNtfy) -> list[tuple[str, str]]:
    return [(message.title, message.message) for message in ntfy.held.values()]


def add_settings(
    db_session: Session,
    user: User,
    *,
    topic: str = "spoons-up-1",
    app_url: str | None = None,
    task_reminder_minutes: int | None = 5,
) -> NotificationSettings:
    user_settings = NotificationSettings(
        user_id=user.id,
        enabled=True,
        topic=topic,
        app_url=app_url,
    )
    db_session.add(user_settings)
    db_session.flush()
    user_settings.task_reminder_minutes = task_reminder_minutes
    return user_settings


def build_task(
    user: User,
    title: str,
    scheduled_date: date,
    start_time: time | None = None,
    end_time: time | None = None,
    *,
    status: TaskStatus = TaskStatus.PENDING,
    goal_id: int | None = None,
) -> Task:
    return Task(
        user_id=user.id,
        goal_id=goal_id,
        title=title,
        scheduled_date=scheduled_date,
        period_start=date(2026, 9, 21),
        start_time=start_time,
        duration_minutes=60 if goal_id is not None else None,
        end_time=end_time,
        status=status.value,
    )


def build_block(
    user: User,
    title: str,
    byweekday: list[int],
    start_time: time,
    duration_minutes: int,
    *,
    notify: bool = True,
) -> Block:
    return Block(
        user_id=user.id,
        title=title,
        byweekday=byweekday,
        start_time=start_time,
        duration_minutes=duration_minutes,
        notify=notify,
    )


def build_meal(
    user: User,
    title: str,
    byweekday: list[int],
    start_time: time,
    *,
    show_on_calendar: bool = True,
    notify: bool = True,
) -> Meal:
    return Meal(
        user_id=user.id,
        title=title,
        byweekday=byweekday,
        start_time=start_time,
        duration_minutes=30,
        show_on_calendar=show_on_calendar,
        notify=notify,
        created_on=date(2026, 9, 1),
    )
