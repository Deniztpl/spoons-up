from datetime import date, datetime
from zoneinfo import ZoneInfo

import pytest
from fastapi.testclient import TestClient
from httpx import Response
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import RoutineItem

pytestmark = pytest.mark.integration

ISTANBUL = ZoneInfo("Europe/Istanbul")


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


def freeze_local(
    monkeypatch: pytest.MonkeyPatch,
    year: int,
    month: int,
    day: int,
    hour: int,
    minute: int = 0,
) -> None:
    """Pin the Routines clock to a wall-clock moment in Istanbul."""
    moment = datetime(year, month, day, hour, minute, tzinfo=ISTANBUL)

    class FrozenDateTime(datetime):
        @classmethod
        def now(cls, tz=None):  # type: ignore[no-untyped-def]
            return moment if tz is None else moment.astimezone(tz)

    monkeypatch.setattr("app.services.routines.datetime", FrozenDateTime)


def add_item(
    client: TestClient,
    headers: dict[str, str],
    title: str,
    *,
    slot: str | None = None,
    parent_id: str | None = None,
) -> dict[str, object]:
    body: dict[str, str] = {"title": title}
    if slot is not None:
        body["slot"] = slot
    if parent_id is not None:
        body["parent_id"] = parent_id
    response = client.post("/api/v1/routines/items", json=body, headers=headers)
    assert response.status_code == 201, response.text
    return response.json()


def check(client: TestClient, headers: dict[str, str], item: dict[str, object], day: str) -> int:
    response = client.post(
        f"/api/v1/routines/items/{item['id']}/check",
        json={"date": day},
        headers=headers,
    )
    return response.status_code


def get_routines(client: TestClient, headers: dict[str, str]) -> dict:  # type: ignore[type-arg]
    response = client.get("/api/v1/routines", headers=headers)
    assert response.status_code == 200, response.text
    return response.json()


def slot_view(routines: dict, slot: str) -> dict:  # type: ignore[type-arg]
    return next(view for view in routines["slots"] if view["slot"] == slot)


def titles(routines: dict, slot: str) -> list[tuple[str, int]]:  # type: ignore[type-arg]
    return [(item["title"], item["position"]) for item in slot_view(routines, slot)["items"]]


def day_percent(routines: dict, day: str) -> int | None:  # type: ignore[type-arg]
    return next(stat["percent"] for stat in routines["stats"]["days"] if stat["date"] == day)


def assert_validation_error(response: Response, field: str) -> None:
    assert response.status_code == 422, response.text
    body = response.json()
    assert body["code"] == "validation_error"
    assert field in body["fields"]


def test_routines_start_empty_with_three_slots(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    freeze_local(monkeypatch, 2026, 12, 3, 10)
    headers = register(client, "routines-empty@example.com")

    routines = get_routines(client, headers)

    assert routines["date"] == "2026-12-03"
    assert routines["day_start"] == "02:00"
    assert routines["slots"] == [
        {"slot": "MORNING", "done": 0, "total": 0, "items": []},
        {"slot": "NOON", "done": 0, "total": 0, "items": []},
        {"slot": "EVENING", "done": 0, "total": 0, "items": []},
    ]
    stats = routines["stats"]
    assert len(stats["days"]) == 30
    assert stats["days"][0]["date"] == "2026-11-03"
    assert stats["days"][-1]["date"] == "2026-12-02"
    assert all(day["percent"] is None for day in stats["days"])
    assert stats["last_7"] is None
    assert stats["last_30"] is None
    assert stats["slots"] == [
        {"slot": "MORNING", "last_7": None, "last_30": None},
        {"slot": "NOON", "last_7": None, "last_30": None},
        {"slot": "EVENING", "last_7": None, "last_30": None},
    ]
    assert stats["items"] == []


def test_the_routine_day_turns_at_the_day_start_instead_of_midnight(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    freeze_local(monkeypatch, 2026, 12, 3, 22)
    headers = register(client, "routines-turn@example.com")
    item = add_item(client, headers, "Brush teeth", slot="EVENING")
    assert item["created_on"] == "2026-12-03"

    freeze_local(monkeypatch, 2026, 12, 4, 0, 30)
    assert get_routines(client, headers)["date"] == "2026-12-03"
    response = client.post(
        f"/api/v1/routines/items/{item['id']}/check",
        json={"date": "2026-12-03"},
        headers=headers,
    )
    assert response.status_code == 201
    assert response.json()["date"] == "2026-12-03"
    assert response.json()["item_id"] == item["id"]

    freeze_local(monkeypatch, 2026, 12, 4, 1, 59)
    assert slot_view(get_routines(client, headers), "EVENING")["done"] == 1

    freeze_local(monkeypatch, 2026, 12, 4, 2)
    routines = get_routines(client, headers)
    assert routines["date"] == "2026-12-04"
    assert slot_view(routines, "EVENING")["items"][0]["checked"] is False
    assert slot_view(routines, "EVENING")["done"] == 0
    assert routines["stats"]["days"][-1] == {"date": "2026-12-03", "percent": 100}


def test_changing_the_day_start_moves_the_turn_at_once(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    freeze_local(monkeypatch, 2026, 12, 4, 3)
    headers = register(client, "routines-settings@example.com")
    assert get_routines(client, headers)["date"] == "2026-12-04"

    response = client.patch(
        "/api/v1/routines/settings",
        json={"day_start": "04:00"},
        headers=headers,
    )
    assert response.status_code == 200
    assert response.json() == {"day_start": "04:00"}

    routines = get_routines(client, headers)
    assert routines["date"] == "2026-12-03"
    assert routines["day_start"] == "04:00"

    for value in ["4:00", "04:00:00", "24:00", "04:60", "", "later", 400]:
        response = client.patch(
            "/api/v1/routines/settings",
            json={"day_start": value},
            headers=headers,
        )
        assert_validation_error(response, "day_start")


def test_items_keep_their_order_within_a_slot(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    freeze_local(monkeypatch, 2026, 12, 3, 10)
    headers = register(client, "routines-order@example.com")
    first = add_item(client, headers, "  Water  ", slot="MORNING")
    second = add_item(client, headers, "Make bed", slot="MORNING")
    third = add_item(client, headers, "Stretch", slot="MORNING")
    evening = add_item(client, headers, "Read", slot="EVENING")

    assert first["title"] == "Water"
    assert (first["position"], second["position"], third["position"]) == (1, 2, 3)
    assert first["parent_id"] is None
    assert first["slot"] == "MORNING"
    assert evening["position"] == 1

    response = client.patch(
        f"/api/v1/routines/items/{third['id']}",
        json={"position": 1},
        headers=headers,
    )
    assert response.status_code == 200
    assert response.json()["position"] == 1
    assert titles(get_routines(client, headers), "MORNING") == [
        ("Stretch", 1),
        ("Water", 2),
        ("Make bed", 3),
    ]

    client.patch(f"/api/v1/routines/items/{first['id']}", json={"position": 99}, headers=headers)
    assert titles(get_routines(client, headers), "MORNING") == [
        ("Stretch", 1),
        ("Make bed", 2),
        ("Water", 3),
    ]

    response = client.patch(
        f"/api/v1/routines/items/{second['id']}",
        json={"slot": "EVENING", "title": "Make the bed"},
        headers=headers,
    )
    assert response.status_code == 200
    assert response.json()["slot"] == "EVENING"
    routines = get_routines(client, headers)
    assert titles(routines, "MORNING") == [("Stretch", 1), ("Water", 2)]
    assert titles(routines, "EVENING") == [("Read", 1), ("Make the bed", 2)]

    client.patch(
        f"/api/v1/routines/items/{second['id']}",
        json={"slot": "MORNING", "position": 1},
        headers=headers,
    )
    routines = get_routines(client, headers)
    assert titles(routines, "MORNING") == [("Make the bed", 1), ("Stretch", 2), ("Water", 3)]
    assert titles(routines, "EVENING") == [("Read", 1)]

    response = client.delete(f"/api/v1/routines/items/{third['id']}", headers=headers)
    assert response.status_code == 204
    routines = get_routines(client, headers)
    assert titles(routines, "MORNING") == [("Make the bed", 1), ("Water", 2)]
    assert slot_view(routines, "NOON") == {"slot": "NOON", "done": 0, "total": 0, "items": []}


def test_sub_items_decide_their_parents_state(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    freeze_local(monkeypatch, 2026, 12, 3, 22)
    headers = register(client, "routines-sub-items@example.com")
    parent = add_item(client, headers, "Skincare", slot="EVENING")
    cleanse = add_item(client, headers, "Cleanse", parent_id=str(parent["id"]))
    moisturize = add_item(client, headers, "Moisturize", parent_id=str(parent["id"]))

    assert cleanse["slot"] is None
    assert cleanse["parent_id"] == parent["id"]
    assert (cleanse["position"], moisturize["position"]) == (1, 2)

    response = client.post(
        f"/api/v1/routines/items/{parent['id']}/check",
        json={"date": "2026-12-03"},
        headers=headers,
    )
    assert_validation_error(response, "item_id")

    assert check(client, headers, cleanse, "2026-12-03") == 201
    evening = slot_view(get_routines(client, headers), "EVENING")
    assert evening["done"] == 0
    assert evening["total"] == 1
    assert evening["items"][0]["checked"] is False
    assert [sub["checked"] for sub in evening["items"][0]["sub_items"]] == [True, False]

    assert check(client, headers, moisturize, "2026-12-03") == 201
    evening = slot_view(get_routines(client, headers), "EVENING")
    assert evening["done"] == 1
    assert evening["items"][0]["checked"] is True

    response = client.post(
        "/api/v1/routines/items",
        json={"title": "Toner", "parent_id": str(cleanse["id"])},
        headers=headers,
    )
    assert_validation_error(response, "parent_id")

    response = client.patch(
        f"/api/v1/routines/items/{cleanse['id']}",
        json={"slot": "MORNING"},
        headers=headers,
    )
    assert_validation_error(response, "slot")


def test_a_parent_follows_its_sub_items_from_the_first_one_on(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    freeze_local(monkeypatch, 2026, 12, 3, 22)
    headers = register(client, "routines-parent-check@example.com")
    parent = add_item(client, headers, "Skincare", slot="EVENING")
    assert check(client, headers, parent, "2026-12-03") == 201

    sub_item = add_item(client, headers, "Cleanse", parent_id=str(parent["id"]))
    item = slot_view(get_routines(client, headers), "EVENING")["items"][0]
    assert item["checked"] is False
    assert item["sub_items"] == [
        {"id": sub_item["id"], "title": "Cleanse", "position": 1, "checked": False}
    ]

    response = client.delete(f"/api/v1/routines/items/{sub_item['id']}", headers=headers)
    assert response.status_code == 204
    assert check(client, headers, parent, "2026-12-03") == 201
    item = slot_view(get_routines(client, headers), "EVENING")["items"][0]
    assert item["checked"] is True
    assert item["sub_items"] == []


def test_deleting_a_parent_deletes_its_sub_items(
    client: TestClient,
    db_session: Session,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    freeze_local(monkeypatch, 2026, 12, 3, 22)
    headers = register(client, "routines-delete-parent@example.com")
    parent = add_item(client, headers, "Skincare", slot="EVENING")
    sub_item = add_item(client, headers, "Cleanse", parent_id=str(parent["id"]))

    assert (
        client.delete(f"/api/v1/routines/items/{parent['id']}", headers=headers).status_code == 204
    )

    assert slot_view(get_routines(client, headers), "EVENING")["items"] == []
    response = client.patch(
        f"/api/v1/routines/items/{sub_item['id']}",
        json={"title": "Wash"},
        headers=headers,
    )
    assert response.status_code == 404
    assert (
        client.delete(f"/api/v1/routines/items/{parent['id']}", headers=headers).status_code == 404
    )
    deleted_on = db_session.scalars(
        select(RoutineItem.deleted_on).where(
            RoutineItem.id.in_([int(str(parent["id"])), int(str(sub_item["id"]))])
        )
    ).all()
    assert deleted_on == [date(2026, 12, 3), date(2026, 12, 3)]


def test_adding_or_deleting_an_item_never_rewrites_earlier_days(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    freeze_local(monkeypatch, 2026, 12, 1, 10)
    headers = register(client, "routines-history@example.com")
    water = add_item(client, headers, "Water", slot="MORNING")
    read = add_item(client, headers, "Read", slot="EVENING")
    assert check(client, headers, water, "2026-12-01") == 201

    freeze_local(monkeypatch, 2026, 12, 2, 10)
    stretch = add_item(client, headers, "Stretch", slot="MORNING")
    for item in (water, read, stretch):
        assert check(client, headers, item, "2026-12-02") == 201

    freeze_local(monkeypatch, 2026, 12, 3, 10)
    routines = get_routines(client, headers)
    assert day_percent(routines, "2026-12-01") == 50
    assert day_percent(routines, "2026-12-02") == 100

    assert client.delete(f"/api/v1/routines/items/{read['id']}", headers=headers).status_code == 204

    routines = get_routines(client, headers)
    assert titles(routines, "MORNING") == [("Water", 1), ("Stretch", 2)]
    assert slot_view(routines, "EVENING")["items"] == []
    assert day_percent(routines, "2026-11-30") is None
    assert day_percent(routines, "2026-12-01") == 50
    assert day_percent(routines, "2026-12-02") == 100

    stats = routines["stats"]
    assert stats["last_7"] == 80
    assert stats["last_30"] == 80
    assert stats["slots"] == [
        {"slot": "MORNING", "last_7": 100, "last_30": 100},
        {"slot": "NOON", "last_7": None, "last_30": None},
        {"slot": "EVENING", "last_7": 50, "last_30": 50},
    ]
    assert stats["items"] == [
        {
            "id": water["id"],
            "title": "Water",
            "slot": "MORNING",
            "last_7": 100,
            "last_30": 100,
        },
        {
            "id": stretch["id"],
            "title": "Stretch",
            "slot": "MORNING",
            "last_7": 100,
            "last_30": 100,
        },
    ]


def test_only_the_current_routine_date_can_change(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    freeze_local(monkeypatch, 2026, 12, 3, 10)
    headers = register(client, "routines-current-date@example.com")
    item = add_item(client, headers, "Water", slot="MORNING")
    path = f"/api/v1/routines/items/{item['id']}/check"

    assert_validation_error(
        client.post(path, json={"date": "2026-12-02"}, headers=headers),
        "date",
    )
    assert_validation_error(
        client.delete(path, params={"date": "2026-12-02"}, headers=headers),
        "date",
    )

    assert check(client, headers, item, "2026-12-03") == 201
    response = client.post(path, json={"date": "2026-12-03"}, headers=headers)
    assert response.status_code == 409
    assert response.json()["code"] == "already_checked"

    assert client.delete(path, params={"date": "2026-12-03"}, headers=headers).status_code == 204
    assert client.delete(path, params={"date": "2026-12-03"}, headers=headers).status_code == 204
    assert slot_view(get_routines(client, headers), "MORNING")["done"] == 0


def test_routine_items_belong_to_their_user(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    freeze_local(monkeypatch, 2026, 12, 3, 10)
    owner = register(client, "routines-owner@example.com")
    other = register(client, "routines-other@example.com")
    item = add_item(client, owner, "Water", slot="MORNING")
    item_path = f"/api/v1/routines/items/{item['id']}"

    assert client.patch(item_path, json={"title": "Tea"}, headers=other).status_code == 404
    assert client.delete(item_path, headers=other).status_code == 404
    assert (
        client.post(f"{item_path}/check", json={"date": "2026-12-03"}, headers=other).status_code
        == 404
    )
    assert (
        client.delete(
            f"{item_path}/check", params={"date": "2026-12-03"}, headers=other
        ).status_code
        == 404
    )
    response = client.post(
        "/api/v1/routines/items",
        json={"title": "Lemon", "parent_id": str(item["id"])},
        headers=other,
    )
    assert response.status_code == 404
    assert all(view["items"] == [] for view in get_routines(client, other)["slots"])
    assert titles(get_routines(client, owner), "MORNING") == [("Water", 1)]


def test_routine_requests_are_validated(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    freeze_local(monkeypatch, 2026, 12, 3, 10)
    headers = register(client, "routines-validation@example.com")
    item = add_item(client, headers, "Water", slot="MORNING")

    for body in [
        {"title": "Both", "slot": "MORNING", "parent_id": str(item["id"])},
        {"title": "Neither"},
    ]:
        response = client.post("/api/v1/routines/items", json=body, headers=headers)
        assert response.status_code == 422
        assert response.json()["code"] == "validation_error"
    assert_validation_error(
        client.post(
            "/api/v1/routines/items", json={"title": "x", "slot": "NIGHT"}, headers=headers
        ),
        "slot",
    )
    assert_validation_error(
        client.post(
            "/api/v1/routines/items",
            json={"title": "   ", "slot": "MORNING"},
            headers=headers,
        ),
        "title",
    )
    item_path = f"/api/v1/routines/items/{item['id']}"
    assert_validation_error(
        client.patch(item_path, json={"position": 0}, headers=headers), "position"
    )
    assert_validation_error(client.patch(item_path, json={"title": None}, headers=headers), "title")
    assert client.get("/api/v1/routines").status_code == 401
