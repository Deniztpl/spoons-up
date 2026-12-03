from datetime import date, datetime, time
from zoneinfo import ZoneInfo

import pytest

from app.core.periods import get_routine_date, get_week_end, get_week_start


@pytest.mark.parametrize(
    ("local_now", "day_start", "expected"),
    [
        (datetime(2026, 12, 4, 0, 30), time(2, 0), date(2026, 12, 3)),
        (datetime(2026, 12, 4, 1, 59), time(2, 0), date(2026, 12, 3)),
        (datetime(2026, 12, 4, 2, 0), time(2, 0), date(2026, 12, 4)),
        (datetime(2026, 12, 4, 23, 59), time(2, 0), date(2026, 12, 4)),
        (datetime(2026, 12, 4, 0, 0), time(0, 0), date(2026, 12, 4)),
        (datetime(2026, 12, 4, 3, 59), time(4, 0), date(2026, 12, 3)),
        (datetime(2027, 1, 1, 1, 0), time(2, 0), date(2026, 12, 31)),
        (
            datetime(2026, 12, 4, 0, 30, tzinfo=ZoneInfo("Europe/Istanbul")),
            time(2, 0),
            date(2026, 12, 3),
        ),
    ],
)
def test_get_routine_date_turns_at_the_day_start(
    local_now: datetime,
    day_start: time,
    expected: date,
) -> None:
    assert get_routine_date(local_now, day_start=day_start) == expected


@pytest.mark.parametrize(
    ("target_date", "week_start_day", "expected"),
    [
        (date(2026, 9, 24), 1, date(2026, 9, 21)),
        (date(2026, 9, 21), 1, date(2026, 9, 21)),
        (date(2026, 9, 20), 1, date(2026, 9, 14)),
        (date(2026, 9, 24), 7, date(2026, 9, 20)),
    ],
)
def test_get_week_start_uses_the_users_week_start_day(
    target_date: date,
    week_start_day: int,
    expected: date,
) -> None:
    assert get_week_start(target_date, week_start_day=week_start_day) == expected


@pytest.mark.parametrize("week_start_day", [0, 8])
def test_get_week_start_rejects_an_invalid_week_start_day(week_start_day: int) -> None:
    with pytest.raises(ValueError, match="week_start_day must be between 1 and 7"):
        get_week_start(date(2026, 9, 24), week_start_day=week_start_day)


@pytest.mark.parametrize(
    ("target_date", "week_start_day", "expected"),
    [
        (date(2026, 9, 24), 1, date(2026, 9, 27)),
        (date(2026, 9, 27), 1, date(2026, 9, 27)),
        (date(2026, 9, 28), 1, date(2026, 10, 4)),
        (date(2026, 9, 24), 7, date(2026, 9, 26)),
    ],
)
def test_get_week_end_is_the_last_day_of_the_users_week(
    target_date: date,
    week_start_day: int,
    expected: date,
) -> None:
    assert get_week_end(target_date, week_start_day=week_start_day) == expected
