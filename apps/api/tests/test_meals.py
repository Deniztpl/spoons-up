from datetime import UTC, date, datetime

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from app.models import Meal, MealEntry, Task
from app.services import meals as meals_module
from app.services import week as week_module

pytestmark = pytest.mark.integration

# Thursday 15:00 in Istanbul; the week runs from Monday 2026-09-21.
NOW = datetime(2026, 9, 24, 12, tzinfo=UTC)
TODAY = "2026-09-24"
YESTERDAY = "2026-09-23"
EVERY_DAY = [1, 2, 3, 4, 5, 6, 7]


@pytest.fixture(autouse=True)
def fixed_time(monkeypatch: pytest.MonkeyPatch) -> None:
    freeze_time(monkeypatch, NOW)


def test_a_meal_is_created_changed_and_deleted(client: TestClient, db_session: Session) -> None:
    headers = register(client, "meals@example.com")

    created = client.post(
        "/api/v1/meals",
        json={
            "title": "  Lunch  ",
            "byweekday": [7, 1],
            "start_time": "12:30",
            "duration_minutes": 30,
        },
        headers=headers,
    )

    assert created.status_code == 201
    meal = created.json()
    assert meal == {
        "id": meal["id"],
        "title": "Lunch",
        "byweekday": [1, 7],
        "start_time": "12:30",
        "duration_minutes": 30,
        "show_on_calendar": True,
        "notify": True,
        "created_on": TODAY,
    }

    for change in (
        {"show_on_calendar": False},
        {"notify": False},
        {"title": "Late lunch", "byweekday": [4], "start_time": "13:15", "duration_minutes": 45},
    ):
        updated = client.patch(f"/api/v1/meals/{meal['id']}", json=change, headers=headers)
        assert updated.status_code == 200, updated.text
        meal = {**meal, **change}
        assert updated.json() == meal

    check(client, headers, meal, TODAY)
    assert client.delete(f"/api/v1/meals/{meal['id']}", headers=headers).status_code == 204
    assert get_day(client, headers)["meals"] == []
    assert db_session.scalar(select(func.count()).select_from(MealEntry)) == 0


@pytest.mark.parametrize(
    ("change", "field"),
    [
        ({"title": " "}, "title"),
        ({"byweekday": []}, "byweekday"),
        ({"byweekday": [8]}, "byweekday.0"),
        ({"start_time": None}, "start_time"),
        ({"duration_minutes": 0}, "duration_minutes"),
        ({"duration_minutes": 1441}, "duration_minutes"),
        ({"show_on_calendar": None}, "show_on_calendar"),
        ({"notify": None}, "notify"),
    ],
)
def test_an_invalid_meal_is_rejected_on_create_and_update(
    client: TestClient,
    change: dict[str, object],
    field: str,
) -> None:
    headers = register(client, "meals-invalid@example.com")
    meal = create_meal(client, headers, "Lunch", "12:30")
    valid = {
        "title": "Lunch",
        "byweekday": EVERY_DAY,
        "start_time": "12:30",
        "duration_minutes": 30,
    }

    created = client.post("/api/v1/meals", json=valid | change, headers=headers)
    updated = client.patch(f"/api/v1/meals/{meal['id']}", json=change, headers=headers)

    for response in (created, updated):
        assert response.status_code == 422, response.text
        assert response.json()["code"] == "validation_error"
        assert field in response.json()["fields"]


def test_a_day_lists_its_meals_in_order_and_the_others_apart(
    client: TestClient,
    db_session: Session,
) -> None:
    headers = register(client, "meals-day@example.com")
    dinner = create_meal(client, headers, "Dinner", "19:30")
    breakfast = create_meal(client, headers, "Breakfast", "08:00")
    brunch = create_meal(client, headers, "Brunch", "10:00", byweekday=[7])
    backdate(db_session, "2026-09-01")
    check(client, headers, breakfast, TODAY)
    check(client, headers, dinner, YESTERDAY)

    today = get_day(client, headers)
    yesterday = get_day(client, headers, date=YESTERDAY)

    assert (today["date"], today["today"]) == (TODAY, TODAY)
    assert [(meal["title"], meal["eaten"]) for meal in today["meals"]] == [
        ("Breakfast", True),
        ("Dinner", False),
    ]
    assert today["other_meals"] == [{**brunch, "created_on": "2026-09-01"}]
    assert (yesterday["date"], yesterday["today"]) == (YESTERDAY, TODAY)
    assert [(meal["title"], meal["eaten"]) for meal in yesterday["meals"]] == [
        ("Breakfast", False),
        ("Dinner", True),
    ]


def test_days_before_a_meal_was_added_do_not_ask_for_it(client: TestClient) -> None:
    headers = register(client, "meals-new@example.com")
    lunch = create_meal(client, headers, "Lunch", "12:30")

    yesterday = get_day(client, headers, date=YESTERDAY)
    checked = client.post(
        f"/api/v1/meals/{lunch['id']}/check",
        json={"date": YESTERDAY},
        headers=headers,
    )

    assert yesterday["meals"] == []
    assert yesterday["other_meals"] == [lunch]
    assert checked.status_code == 422
    assert "date" in checked.json()["fields"]


def test_a_meal_is_checked_once_a_day_and_unchecked_without_a_trace(
    client: TestClient,
    db_session: Session,
) -> None:
    headers = register(client, "meals-check@example.com")
    lunch = create_meal(client, headers, "Lunch", "12:30")
    path = f"/api/v1/meals/{lunch['id']}/check"

    first = client.post(path, json={"date": TODAY}, headers=headers)
    second = client.post(path, json={"date": TODAY}, headers=headers)

    assert first.status_code == 201
    assert first.json()["eaten_at"].endswith("Z")
    assert {**first.json(), "eaten_at": None} == {
        "meal_id": lunch["id"],
        "date": TODAY,
        "eaten_at": None,
    }
    assert second.status_code == 409
    assert second.json()["code"] == "already_checked"

    for _ in range(2):
        assert client.delete(path, params={"date": TODAY}, headers=headers).status_code == 204
    assert get_day(client, headers)["meals"][0]["eaten"] is False
    assert db_session.scalar(select(func.count()).select_from(MealEntry)) == 0


def test_only_planned_days_up_to_today_can_be_checked_or_shown(
    client: TestClient,
    db_session: Session,
) -> None:
    headers = register(client, "meals-dates@example.com")
    lunch = create_meal(client, headers, "Lunch", "12:30", byweekday=[4, 5])
    backdate(db_session, "2026-09-01")

    for target_date, status_code in (
        ("2026-09-17", 201),
        (TODAY, 201),
        # Friday is planned but has not come; Wednesday came but is not planned.
        ("2026-09-25", 422),
        (YESTERDAY, 422),
    ):
        response = client.post(
            f"/api/v1/meals/{lunch['id']}/check",
            json={"date": target_date},
            headers=headers,
        )
        assert response.status_code == status_code, target_date
    tomorrow = client.get("/api/v1/meals", params={"date": "2026-09-25"}, headers=headers)
    assert tomorrow.status_code == 422
    assert "date" in tomorrow.json()["fields"]


def test_the_day_turns_at_the_users_midnight(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    headers = register(client, "meals-midnight@example.com")
    snack = create_meal(client, headers, "Night snack", "22:30")

    # 00:20 on Friday in Istanbul is still Thursday in UTC.
    freeze_time(monkeypatch, datetime(2026, 9, 24, 21, 20, tzinfo=UTC))
    check(client, headers, snack, TODAY)

    assert get_day(client, headers)["date"] == "2026-09-25"
    assert get_day(client, headers)["meals"][0]["eaten"] is False
    assert get_day(client, headers, date=TODAY)["meals"][0]["eaten"] is True


def test_percentages_cover_planned_meals_and_end_yesterday(
    client: TestClient,
    db_session: Session,
) -> None:
    headers = register(client, "meals-stats@example.com")
    assert (get_day(client, headers)["last_7"], get_day(client, headers)["last_30"]) == (None, None)
    lunch = create_meal(client, headers, "Lunch", "12:30")
    dinner = create_meal(client, headers, "Dinner", "19:30", byweekday=[1, 2, 3])
    assert (get_day(client, headers)["last_7"], get_day(client, headers)["last_30"]) == (None, None)

    # Added on Monday 2026-09-14: ten days of lunch and six of dinner before today.
    backdate(db_session, "2026-09-14")
    for day in ("2026-09-15", "2026-09-18", "2026-09-22", YESTERDAY, TODAY):
        check(client, headers, lunch, day)
    for day in ("2026-09-21", "2026-09-22"):
        check(client, headers, dinner, day)

    day = get_day(client, headers)
    # Seven days hold 7 lunches and 3 dinners, 5 of them eaten; all days hold 16, 6 eaten.
    assert day["last_7"] == 50
    # 37.5 is rounded up.
    assert day["last_30"] == 38
    # They do not depend on the day being shown.
    assert get_day(client, headers, date=YESTERDAY)["last_7"] == 50


def test_percentages_cover_exactly_seven_and_thirty_days(
    client: TestClient,
    db_session: Session,
) -> None:
    headers = register(client, "meals-stats-days@example.com")
    lunch = create_meal(client, headers, "Lunch", "12:30")
    backdate(db_session, "2026-08-01")
    # The first day of each stretch, and the day before it.
    for day in ("2026-08-24", "2026-08-25", "2026-09-16", "2026-09-17"):
        check(client, headers, lunch, day)

    day = get_day(client, headers)

    # 1 of 7 and 3 of 30.
    assert (day["last_7"], day["last_30"]) == (14, 10)


def test_week_shows_calendar_meals_with_the_same_record(
    client: TestClient,
    db_session: Session,
) -> None:
    headers = register(client, "meals-week@example.com")
    lunch = create_meal(client, headers, "Lunch", "12:30", byweekday=[2, 4, 6])
    create_meal(client, headers, "Snack", "16:00", show_on_calendar=False)
    # Added today, so Wednesday does not ask for it.
    breakfast = create_meal(client, headers, "Breakfast", "08:00", byweekday=[3, 4])
    db_session.execute(
        update(Meal).where(Meal.id == int(str(lunch["id"]))).values(created_on=date(2026, 9, 1))
    )
    db_session.commit()
    check(client, headers, lunch, "2026-09-22")

    days = client.get("/api/v1/week", headers=headers).json()["days"]

    part = {
        "meal_id": lunch["id"],
        "title": "Lunch",
        "start_time": "12:30",
        "duration_minutes": 30,
        "eaten": False,
    }
    assert [day["meals"] for day in days] == [
        [],
        [{**part, "eaten": True}],
        [],
        [{**part, "meal_id": breakfast["id"], "title": "Breakfast", "start_time": "08:00"}, part],
        [],
        [part],
        [],
    ]
    assert db_session.scalar(select(func.count()).select_from(Task)) == 0


def test_another_users_meals_are_not_reachable(client: TestClient) -> None:
    owner = register(client, "meals-owner@example.com")
    stranger = register(client, "meals-stranger@example.com")
    lunch = create_meal(client, owner, "Lunch", "12:30")
    path = f"/api/v1/meals/{lunch['id']}"

    responses = [
        client.patch(path, json={"title": "Mine"}, headers=stranger),
        client.delete(path, headers=stranger),
        client.post(f"{path}/check", json={"date": TODAY}, headers=stranger),
        client.delete(f"{path}/check", params={"date": TODAY}, headers=stranger),
    ]

    assert [response.status_code for response in responses] == [404] * 4
    assert get_day(client, stranger)["meals"] == []
    assert get_day(client, stranger)["other_meals"] == []
    assert get_day(client, owner)["meals"] == [{**lunch, "eaten": False}]
    assert client.get("/api/v1/meals").status_code == 401


def freeze_time(monkeypatch: pytest.MonkeyPatch, observed_at: datetime) -> None:
    class FixedDateTime(datetime):
        @classmethod
        def now(cls, tz=None):  # type: ignore[no-untyped-def]
            return observed_at if tz is None else observed_at.astimezone(tz)

    for module in (meals_module, week_module):
        monkeypatch.setattr(module, "datetime", FixedDateTime)


def backdate(db_session: Session, created_on: str) -> None:
    db_session.execute(update(Meal).values(created_on=date.fromisoformat(created_on)))
    db_session.commit()


def register(client: TestClient, email: str) -> dict[str, str]:
    response = client.post(
        "/api/v1/auth/register",
        json={
            "email": email,
            "password": "password123",
            "timezone": "Europe/Istanbul",
        },
    )
    assert response.status_code == 201
    return {"Authorization": f"Bearer {response.json()['access_token']}"}


def create_meal(
    client: TestClient,
    headers: dict[str, str],
    title: str,
    start_time: str,
    *,
    byweekday: list[int] | None = None,
    show_on_calendar: bool = True,
) -> dict[str, object]:
    response = client.post(
        "/api/v1/meals",
        json={
            "title": title,
            "byweekday": byweekday or EVERY_DAY,
            "start_time": start_time,
            "duration_minutes": 30,
            "show_on_calendar": show_on_calendar,
        },
        headers=headers,
    )
    assert response.status_code == 201, response.text
    return response.json()


def check(
    client: TestClient,
    headers: dict[str, str],
    meal: dict[str, object],
    target_date: str,
) -> None:
    response = client.post(
        f"/api/v1/meals/{meal['id']}/check",
        json={"date": target_date},
        headers=headers,
    )
    assert response.status_code == 201, response.text


def get_day(
    client: TestClient,
    headers: dict[str, str],
    *,
    date: str | None = None,
) -> dict:  # type: ignore[type-arg]
    response = client.get(
        "/api/v1/meals",
        params={"date": date} if date is not None else {},
        headers=headers,
    )
    assert response.status_code == 200, response.text
    return response.json()
