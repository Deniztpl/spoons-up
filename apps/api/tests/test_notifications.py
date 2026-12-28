import re

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import NotificationSettings, User
from app.repositories.notifications import NotificationRepository
from tests.fake_ntfy import FakeNtfy

pytestmark = pytest.mark.integration


def test_notifications_are_off_until_they_are_turned_on(client: TestClient) -> None:
    headers = register(client, "notifications@example.com")

    assert get_notifications(client, headers) == {
        "enabled": False,
        "topic": None,
        "subscribe_url": None,
        "task_reminder_minutes": 5,
        "has_failed": False,
    }

    turned_on = client.patch(
        "/api/v1/notifications",
        json={"enabled": True, "app_url": "https://app.example/"},
        headers=headers,
    )

    assert turned_on.status_code == 200
    body = turned_on.json()
    assert re.fullmatch(r"spoons-up-[0-9a-f]{32}", body["topic"])
    assert body == {
        "enabled": True,
        "topic": body["topic"],
        "subscribe_url": f"ntfy://ntfy.test/{body['topic']}?display=Spoons Up",
        "task_reminder_minutes": 5,
        "has_failed": False,
    }
    assert get_notifications(client, headers) == body


def test_the_topic_survives_turning_notifications_off(client: TestClient) -> None:
    headers = register(client, "notifications-topic@example.com")
    first = patch_notifications(client, headers, {"enabled": True})

    turned_off = patch_notifications(client, headers, {"enabled": False})
    turned_on = patch_notifications(client, headers, {"enabled": True})

    assert turned_off == {**first, "enabled": False}
    assert turned_on == first


def test_a_second_first_change_keeps_the_topic_of_the_first(
    client: TestClient,
    db_session: Session,
) -> None:
    register(client, "notifications-race@example.com")
    repository = NotificationRepository(db_session)
    with db_session.begin():
        user_id = db_session.scalars(select(User.id)).one()
        repository.create_settings_if_missing(user_id=user_id, topic="spoons-up-first")
        # Two tabs turning notifications on at once.
        repository.create_settings_if_missing(user_id=user_id, topic="spoons-up-second")
        settings = repository.get_settings(user_id=user_id)

    assert settings is not None
    assert (settings.topic, settings.task_reminder_minutes) == ("spoons-up-first", 5)


def test_every_user_has_their_own_topic(client: TestClient) -> None:
    topics = {
        patch_notifications(client, register(client, email), {"enabled": True})["topic"]
        for email in ("notifications-1@example.com", "notifications-2@example.com")
    }

    assert len(topics) == 2


def test_the_task_reminder_can_be_changed_and_turned_off(client: TestClient) -> None:
    headers = register(client, "notifications-lead@example.com")

    assert patch_notifications(client, headers, {"task_reminder_minutes": 15}) == {
        **get_notifications(client, headers),
        "enabled": False,
        "task_reminder_minutes": 15,
    }
    assert patch_notifications(client, headers, {"enabled": True})["task_reminder_minutes"] == 15
    changed = patch_notifications(client, headers, {"task_reminder_minutes": None})
    assert changed["task_reminder_minutes"] is None
    assert changed["enabled"] is True


@pytest.mark.parametrize(
    ("body", "field"),
    [
        ({"enabled": None}, "enabled"),
        ({"app_url": None}, "app_url"),
        ({"app_url": "javascript:alert(1)"}, "app_url"),
        ({"app_url": "https://app.example/path"}, "app_url"),
        ({"task_reminder_minutes": -1}, "task_reminder_minutes"),
        ({"task_reminder_minutes": 61}, "task_reminder_minutes"),
    ],
)
def test_invalid_notification_settings_are_rejected(
    client: TestClient,
    db_session: Session,
    body: dict[str, object],
    field: str,
) -> None:
    headers = register(client, "notifications-invalid@example.com")

    response = client.patch("/api/v1/notifications", json=body, headers=headers)

    assert response.status_code == 422
    assert field in response.json()["fields"]
    assert db_session.scalar(select(NotificationSettings)) is None


def test_the_answer_says_when_ntfy_refused_reminders(client: TestClient, ntfy: FakeNtfy) -> None:
    headers = register(client, "notifications-failed@example.com")
    client.post(
        "/api/v1/blocks",
        json={
            "title": "Sleep",
            "byweekday": [1, 2, 3, 4, 5, 6, 7],
            "start_time": "23:30",
            "duration_minutes": 480,
        },
        headers=headers,
    )
    ntfy.accepts = 0

    assert patch_notifications(client, headers, {"enabled": True})["has_failed"] is True

    ntfy.accepts = None
    assert patch_notifications(client, headers, {"enabled": True})["has_failed"] is False
    assert [message.title for message in ntfy.published] == ["Sleep"]


def test_a_test_notification_is_sent_at_once(client: TestClient, ntfy: FakeNtfy) -> None:
    headers = register(client, "notifications-test@example.com")
    topic = patch_notifications(client, headers, {"enabled": True})["topic"]

    response = client.post("/api/v1/notifications/test", headers=headers)

    assert response.status_code == 204
    [message] = ntfy.published
    assert (message.topic, message.priority, message.deliver_at) == (topic, 5, None)
    # Without a sequence ID a second test rings again instead of replacing the first.
    assert message.sequence_id is None


def test_a_test_notification_needs_notifications_on_and_ntfy_reachable(
    client: TestClient,
    ntfy: FakeNtfy,
) -> None:
    headers = register(client, "notifications-test-errors@example.com")

    never_on = client.post("/api/v1/notifications/test", headers=headers)
    patch_notifications(client, headers, {"enabled": True})
    patch_notifications(client, headers, {"enabled": False})
    turned_off = client.post("/api/v1/notifications/test", headers=headers)
    patch_notifications(client, headers, {"enabled": True})
    ntfy.accepts = 0
    unreachable = client.post("/api/v1/notifications/test", headers=headers)

    assert (never_on.status_code, never_on.json()["code"]) == (409, "notifications_off")
    assert (turned_off.status_code, turned_off.json()["code"]) == (409, "notifications_off")
    assert unreachable.status_code == 503
    assert unreachable.json()["code"] == "notifications_unavailable"
    assert ntfy.published == []


@pytest.mark.parametrize(
    ("method", "path"),
    [("GET", ""), ("PATCH", ""), ("POST", "/test")],
)
def test_notifications_require_a_token(client: TestClient, method: str, path: str) -> None:
    response = client.request(method, f"/api/v1/notifications{path}", json={})

    assert response.status_code == 401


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


def get_notifications(client: TestClient, headers: dict[str, str]) -> dict[str, object]:
    response = client.get("/api/v1/notifications", headers=headers)
    assert response.status_code == 200, response.text
    return response.json()


def patch_notifications(
    client: TestClient,
    headers: dict[str, str],
    body: dict[str, object],
) -> dict[str, object]:
    response = client.patch("/api/v1/notifications", json=body, headers=headers)
    assert response.status_code == 200, response.text
    return response.json()
