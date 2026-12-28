from datetime import UTC, datetime

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import Task, User
from app.services import week as week_service_module

pytestmark = pytest.mark.integration

# A Thursday; its week runs from Monday 2026-09-21 to Sunday 2026-09-27.
OBSERVED_AT = datetime(2026, 9, 24, 12, tzinfo=UTC)
EVERY_DAY = [1, 2, 3, 4, 5, 6, 7]


@pytest.fixture(autouse=True)
def fixed_week_service_time(monkeypatch: pytest.MonkeyPatch) -> None:
    class FixedDateTime(datetime):
        @classmethod
        def now(cls, tz=None):  # type: ignore[no-untyped-def]
            return OBSERVED_AT if tz is None else OBSERVED_AT.astimezone(tz)

    monkeypatch.setattr(week_service_module, "datetime", FixedDateTime)


def test_a_block_is_created_changed_and_deleted(client: TestClient) -> None:
    headers = register(client, "blocks@example.com")

    created = client.post(
        "/api/v1/blocks",
        json={
            "title": "  Work  ",
            "byweekday": [5, 1, 3],
            "start_time": "09:00",
            "duration_minutes": 540,
        },
        headers=headers,
    )

    assert created.status_code == 201
    block = created.json()
    assert block["created_at"].endswith("Z")
    assert {key: value for key, value in block.items() if key != "created_at"} == {
        "id": block["id"],
        "title": "Work",
        "byweekday": [1, 3, 5],
        "start_time": "09:00",
        "duration_minutes": 540,
        "notify": True,
    }

    # One field alone leaves the rest; together they all change.
    for change in (
        {"start_time": "10:30"},
        {"title": "Shift", "byweekday": [7, 6], "start_time": "08:00", "duration_minutes": 1440},
        {"duration_minutes": 1},
    ):
        updated = client.patch(f"/api/v1/blocks/{block['id']}", json=change, headers=headers)
        assert updated.status_code == 200, updated.text
        expected = {**block, **change}
        expected["byweekday"] = sorted(expected["byweekday"])
        assert updated.json() == expected
        assert get_week(client, headers)["blocks"] == [expected]
        block = expected

    assert client.delete(f"/api/v1/blocks/{block['id']}", headers=headers).status_code == 204
    week = get_week(client, headers)
    assert week["blocks"] == []
    assert all(day["blocks"] == [] for day in week["days"])


@pytest.mark.parametrize(
    ("change", "field"),
    [
        ({"title": "   "}, "title"),
        ({"byweekday": []}, "byweekday"),
        ({"byweekday": [0]}, "byweekday.0"),
        ({"byweekday": [1, 1]}, "byweekday"),
        ({"start_time": None}, "start_time"),
        ({"duration_minutes": 0}, "duration_minutes"),
        ({"duration_minutes": 1441}, "duration_minutes"),
        ({"notify": None}, "notify"),
    ],
)
def test_an_invalid_block_is_rejected_on_create_and_update(
    client: TestClient,
    change: dict[str, object],
    field: str,
) -> None:
    headers = register(client, "blocks-invalid@example.com")
    block = create_block(client, headers, "Sleep", EVERY_DAY, "23:30", 480)
    valid = {
        "title": "Sleep",
        "byweekday": EVERY_DAY,
        "start_time": "23:30",
        "duration_minutes": 480,
    }

    created = client.post("/api/v1/blocks", json=valid | change, headers=headers)
    updated = client.patch(f"/api/v1/blocks/{block['id']}", json=change, headers=headers)

    for response in (created, updated):
        assert response.status_code == 422, response.text
        assert response.json()["code"] == "validation_error"
        assert field in response.json()["fields"]


def test_another_users_block_is_not_found_and_not_shown(client: TestClient) -> None:
    owner = register(client, "blocks-owner@example.com")
    stranger = register(client, "blocks-stranger@example.com")
    block = create_block(client, owner, "Sleep", EVERY_DAY, "23:30", 480)

    assert (
        client.patch(
            f"/api/v1/blocks/{block['id']}",
            json={"title": "Mine"},
            headers=stranger,
        ).status_code
        == 404
    )
    assert client.delete(f"/api/v1/blocks/{block['id']}", headers=stranger).status_code == 404
    assert get_week(client, stranger)["blocks"] == []
    assert get_week(client, owner)["blocks"] == [block]


def test_week_shows_a_block_on_its_weekdays(client: TestClient) -> None:
    headers = register(client, "blocks-week@example.com")
    core = create_block(client, headers, "Core", [3, 6, 7], "12:20", 10)

    week = get_week(client, headers)

    part = {
        "block_id": core["id"],
        "title": "Core",
        "start_time": "12:20",
        "duration_minutes": 10,
    }
    assert [day["blocks"] for day in week["days"]] == [[], [], [part], [], [], [part], [part]]


def test_week_cuts_a_block_at_midnight(client: TestClient) -> None:
    headers = register(client, "blocks-midnight@example.com")
    sleep = create_block(client, headers, "Sleep", EVERY_DAY, "23:30", 480)
    morning = {
        "block_id": sleep["id"],
        "title": "Sleep",
        "start_time": "00:00",
        "duration_minutes": 450,
    }
    night = {
        "block_id": sleep["id"],
        "title": "Sleep",
        "start_time": "23:30",
        "duration_minutes": 30,
    }

    # Monday opens with the end of the night that began on the Sunday before the shown week.
    for start in (None, "2026-10-08"):
        week = get_week(client, headers, start=start)
        assert [day["blocks"] for day in week["days"]] == [[morning, night]] * 7


def test_a_block_that_ends_at_midnight_leaves_the_next_day_empty(client: TestClient) -> None:
    headers = register(client, "blocks-until-midnight@example.com")
    create_block(client, headers, "Wind down", [1], "22:30", 90)
    create_block(client, headers, "Night shift", [7], "23:00", 120)

    parts = [
        [(part["title"], part["start_time"], part["duration_minutes"]) for part in day["blocks"]]
        for day in get_week(client, headers)["days"]
    ]

    # The Sunday shift of the week before still reaches into this Monday.
    assert parts == [
        [("Night shift", "00:00", 60), ("Wind down", "22:30", 90)],
        [],
        [],
        [],
        [],
        [],
        [("Night shift", "23:00", 60)],
    ]


def test_week_follows_the_users_week_start(client: TestClient, db_session: Session) -> None:
    headers = register(client, "blocks-sunday@example.com")
    with db_session.begin():
        user = db_session.scalar(select(User).where(User.email == "blocks-sunday@example.com"))
        assert user is not None
        user.week_start_day = 7
    create_block(client, headers, "Late film", [6], "23:00", 120)

    days = get_week(client, headers)["days"]

    # Sunday opens the week with the end of Saturday's block, and Saturday closes it.
    assert days[0]["date"] == "2026-09-20"
    assert [part["start_time"] for part in days[0]["blocks"]] == ["00:00"]
    assert [part["start_time"] for part in days[6]["blocks"]] == ["23:00"]


def test_blocks_make_no_tasks(client: TestClient, db_session: Session) -> None:
    headers = register(client, "blocks-no-tasks@example.com")
    create_block(client, headers, "Sleep", EVERY_DAY, "23:30", 480)

    today = client.get("/api/v1/today", headers=headers).json()
    journal = client.get("/api/v1/journal", headers=headers).json()

    assert today["tasks"] == []
    assert today["left_behind"]["count"] == 0
    assert journal["active"] == []
    assert all(day["tasks"] == [] for day in get_week(client, headers)["days"])
    assert db_session.scalar(select(func.count()).select_from(Task)) == 0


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


def create_block(
    client: TestClient,
    headers: dict[str, str],
    title: str,
    byweekday: list[int],
    start_time: str,
    duration_minutes: int,
) -> dict[str, object]:
    response = client.post(
        "/api/v1/blocks",
        json={
            "title": title,
            "byweekday": byweekday,
            "start_time": start_time,
            "duration_minutes": duration_minutes,
        },
        headers=headers,
    )
    assert response.status_code == 201, response.text
    return response.json()


def get_week(
    client: TestClient,
    headers: dict[str, str],
    *,
    start: str | None = None,
) -> dict:  # type: ignore[type-arg]
    response = client.get(
        "/api/v1/week",
        params={"start": start} if start is not None else {},
        headers=headers,
    )
    assert response.status_code == 200, response.text
    return response.json()
