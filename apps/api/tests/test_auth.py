from datetime import UTC, datetime, timedelta

import httpx
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config.app import settings
from app.core.security import hash_refresh_token, verify_password
from app.models import RefreshToken, User

pytestmark = pytest.mark.integration

REGISTER_PAYLOAD = {
    "email": "Deniz@Example.COM",
    "password": "password123",
    "timezone": "Europe/Istanbul",
}


def register(client: TestClient, **overrides: str) -> dict[str, str]:
    payload = REGISTER_PAYLOAD | overrides
    response = client.post("/api/v1/auth/register", json=payload)
    assert response.status_code == 201
    return response.json()


def test_register_persists_normalized_user_and_hashed_tokens(
    client: TestClient,
    db_session: Session,
) -> None:
    response = client.post("/api/v1/auth/register", json=REGISTER_PAYLOAD)

    assert response.status_code == 201
    body = response.json()
    assert body["token_type"] == "bearer"
    assert body["access_token"]
    assert body["refresh_token"]
    assert response.cookies["refresh_token"] == body["refresh_token"]
    cookie = response.headers["set-cookie"]
    assert "refresh_token=" in cookie
    assert "HttpOnly" in cookie
    assert "Path=/api/v1/auth" in cookie
    assert "SameSite=lax" in cookie
    assert "Secure" not in cookie

    user = db_session.scalar(select(User).where(User.email == "deniz@example.com"))
    assert user is not None
    assert user.timezone == "Europe/Istanbul"
    assert user.week_start_day == 1
    assert user.password_hash != REGISTER_PAYLOAD["password"]
    assert verify_password(REGISTER_PAYLOAD["password"], user.password_hash)

    stored_token = db_session.scalar(select(RefreshToken).where(RefreshToken.user_id == user.id))
    assert stored_token is not None
    assert stored_token.token_hash == hash_refresh_token(body["refresh_token"])


@pytest.mark.parametrize(
    ("overrides", "field"),
    [
        ({"password": "short"}, "password"),
        ({"timezone": "Not/A-Timezone"}, "timezone"),
    ],
)
def test_register_validates_password_and_timezone(
    client: TestClient,
    overrides: dict[str, str],
    field: str,
) -> None:
    response = client.post("/api/v1/auth/register", json=REGISTER_PAYLOAD | overrides)

    assert response.status_code == 422
    assert response.json()["code"] == "validation_error"
    assert field in response.json()["fields"]


def test_duplicate_email_returns_conflict(client: TestClient) -> None:
    register(client)

    response = client.post(
        "/api/v1/auth/register",
        json=REGISTER_PAYLOAD | {"email": "deniz@example.com"},
    )

    assert response.status_code == 409
    assert response.json() == {
        "code": "email_taken",
        "message": "Email already registered",
    }


def test_register_rejects_new_users_when_registration_is_disabled(
    client: TestClient,
    db_session: Session,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(settings, "registration_enabled", False)

    response = client.post("/api/v1/auth/register", json=REGISTER_PAYLOAD)

    assert response.status_code == 403
    assert response.json() == {
        "code": "registration_closed",
        "message": "Registration is closed",
    }
    assert db_session.scalar(select(User).where(User.email == "deniz@example.com")) is None


def test_login_uses_same_error_for_unknown_email_and_wrong_password(
    client: TestClient,
) -> None:
    register(client)

    wrong_password = client.post(
        "/api/v1/auth/login",
        json={"email": "deniz@example.com", "password": "wrong-password"},
    )
    unknown_email = client.post(
        "/api/v1/auth/login",
        json={"email": "nobody@example.com", "password": "wrong-password"},
    )

    expected = {"code": "invalid_credentials", "message": "Invalid email or password"}
    assert wrong_password.status_code == 401
    assert unknown_email.status_code == 401
    assert wrong_password.json() == expected
    assert unknown_email.json() == expected
    assert wrong_password.headers["www-authenticate"] == "Bearer"
    assert unknown_email.headers["www-authenticate"] == "Bearer"


def test_login_returns_tokens_in_body_and_cookie(client: TestClient) -> None:
    register(client)

    response = client.post(
        "/api/v1/auth/login",
        json={"email": "DENIZ@example.com", "password": REGISTER_PAYLOAD["password"]},
    )

    assert response.status_code == 200
    assert response.json()["access_token"]
    assert response.cookies["refresh_token"] == response.json()["refresh_token"]


def test_login_locks_email_after_five_failures_even_with_correct_password(
    client: TestClient,
) -> None:
    register(client, email="locked@example.com")

    failures = [
        client.post(
            "/api/v1/auth/login",
            json={"email": "LOCKED@example.com", "password": "wrong-password"},
        )
        for _ in range(5)
    ]
    blocked = client.post(
        "/api/v1/auth/login",
        json={"email": "locked@example.com", "password": "password123"},
    )

    assert all(response.status_code == 401 for response in failures)
    assert blocked.status_code == 429
    assert blocked.json() == {
        "code": "too_many_attempts",
        "message": "Too many login attempts. Try again later",
    }


def test_successful_login_before_limit_clears_failures(client: TestClient) -> None:
    register(client, email="reset-attempts@example.com")
    payload = {"email": "reset-attempts@example.com", "password": "wrong-password"}
    for _ in range(4):
        assert client.post("/api/v1/auth/login", json=payload).status_code == 401

    success = client.post(
        "/api/v1/auth/login",
        json={"email": "reset-attempts@example.com", "password": "password123"},
    )
    next_failure = client.post("/api/v1/auth/login", json=payload)
    next_success = client.post(
        "/api/v1/auth/login",
        json={"email": "reset-attempts@example.com", "password": "password123"},
    )

    assert success.status_code == 200
    assert next_failure.status_code == 401
    assert next_success.status_code == 200


def test_login_limit_does_not_affect_other_emails(client: TestClient) -> None:
    register(client, email="limited@example.com")
    register(client, email="unaffected@example.com")
    for _ in range(5):
        response = client.post(
            "/api/v1/auth/login",
            json={"email": "limited@example.com", "password": "wrong-password"},
        )
        assert response.status_code == 401

    unaffected = client.post(
        "/api/v1/auth/login",
        json={"email": "unaffected@example.com", "password": "password123"},
    )

    assert unaffected.status_code == 200


def test_refresh_prefers_body_over_cookie(client: TestClient) -> None:
    original = register(client)
    client.cookies.set("refresh_token", "invalid-cookie", path="/api/v1/auth")

    rotated_response = client.post(
        "/api/v1/auth/refresh",
        json={"refresh_token": original["refresh_token"]},
    )

    assert rotated_response.status_code == 200
    assert rotated_response.json()["refresh_token"] != original["refresh_token"]


def _backdate_revocation(db_session: Session, raw_token: str, *, seconds: int) -> None:
    stored = db_session.scalar(
        select(RefreshToken).where(RefreshToken.token_hash == hash_refresh_token(raw_token))
    )
    assert stored is not None and stored.revoked_at is not None
    stored.revoked_at = stored.revoked_at - timedelta(seconds=seconds)
    db_session.commit()


def test_retry_after_a_lost_rotation_response_keeps_the_session(client: TestClient) -> None:
    # The first rotation reached the server, but the client never got the answer
    # and retries with the token it still holds.
    original = register(client)
    payload = {"refresh_token": original["refresh_token"]}

    lost = client.post("/api/v1/auth/refresh", json=payload)
    retry = client.post("/api/v1/auth/refresh", json=payload)

    assert lost.status_code == 200
    assert retry.status_code == 200
    retried = retry.json()
    assert retried["refresh_token"] not in (original["refresh_token"], lost.json()["refresh_token"])

    # Neither the retry's token nor the one whose response was lost is revoked.
    after_retry = client.post(
        "/api/v1/auth/refresh",
        json={"refresh_token": retried["refresh_token"]},
    )
    after_lost = client.post(
        "/api/v1/auth/refresh",
        json={"refresh_token": lost.json()["refresh_token"]},
    )
    assert after_retry.status_code == 200
    assert after_lost.status_code == 200


def _refresh(client: TestClient, raw_token: str) -> httpx.Response:
    return client.post("/api/v1/auth/refresh", json={"refresh_token": raw_token})


def test_replay_after_the_grace_revokes_every_session(
    client: TestClient,
    db_session: Session,
) -> None:
    original = register(client)
    rotated = _refresh(client, original["refresh_token"]).json()
    # The client got the replacement and used it, so the original is no
    # longer the token it holds.
    current = _refresh(client, rotated["refresh_token"]).json()
    _backdate_revocation(db_session, original["refresh_token"], seconds=121)

    replay = _refresh(client, original["refresh_token"])
    after_replay = _refresh(client, current["refresh_token"])

    assert replay.status_code == 401
    assert after_replay.status_code == 401
    assert replay.json()["code"] == "invalid_token"
    assert after_replay.json()["code"] == "invalid_token"


def test_lost_cookie_keeps_the_session_after_the_grace(
    client: TestClient,
    db_session: Session,
) -> None:
    # The phone never stored the rotated token and comes back minutes later
    # with the one before it.
    original = register(client)
    undelivered = _refresh(client, original["refresh_token"]).json()
    _backdate_revocation(db_session, original["refresh_token"], seconds=600)

    recovered = _refresh(client, original["refresh_token"])

    assert recovered.status_code == 200
    new_token = recovered.json()["refresh_token"]
    assert new_token not in (original["refresh_token"], undelivered["refresh_token"])
    assert _refresh(client, new_token).status_code == 200


def test_lost_cookie_recovers_again_after_a_second_loss(
    client: TestClient,
    db_session: Session,
) -> None:
    original = register(client)
    _refresh(client, original["refresh_token"])
    _backdate_revocation(db_session, original["refresh_token"], seconds=600)
    _refresh(client, original["refresh_token"])
    _backdate_revocation(db_session, original["refresh_token"], seconds=600)

    again = _refresh(client, original["refresh_token"])

    assert again.status_code == 200
    assert _refresh(client, again.json()["refresh_token"]).status_code == 200


def test_using_the_lost_token_after_recovery_revokes_every_session(
    client: TestClient,
    db_session: Session,
) -> None:
    # Whoever holds the token the client lost is not the client.
    original = register(client)
    undelivered = _refresh(client, original["refresh_token"]).json()
    _backdate_revocation(db_session, original["refresh_token"], seconds=600)
    recovered = _refresh(client, original["refresh_token"]).json()

    replay = _refresh(client, undelivered["refresh_token"])
    after_replay = _refresh(client, recovered["refresh_token"])

    assert replay.status_code == 401
    assert after_replay.status_code == 401


def test_two_tabs_recovering_the_same_token_both_keep_the_session(
    client: TestClient,
    db_session: Session,
) -> None:
    original = register(client)
    _refresh(client, original["refresh_token"])
    _backdate_revocation(db_session, original["refresh_token"], seconds=600)

    first_tab = _refresh(client, original["refresh_token"])
    second_tab = _refresh(client, original["refresh_token"])

    assert first_tab.status_code == 200
    assert second_tab.status_code == 200
    assert _refresh(client, first_tab.json()["refresh_token"]).status_code == 200
    assert _refresh(client, second_tab.json()["refresh_token"]).status_code == 200


def test_expired_token_gets_no_recovery(
    client: TestClient,
    db_session: Session,
) -> None:
    original = register(client)
    _refresh(client, original["refresh_token"])
    stored = db_session.scalar(
        select(RefreshToken).where(
            RefreshToken.token_hash == hash_refresh_token(original["refresh_token"])
        )
    )
    assert stored is not None and stored.revoked_at is not None
    stored.revoked_at = stored.revoked_at - timedelta(days=31)
    stored.expires_at = datetime.now(UTC) - timedelta(seconds=1)
    db_session.commit()

    response = _refresh(client, original["refresh_token"])

    assert response.status_code == 401


def test_logged_out_token_gets_no_grace(client: TestClient) -> None:
    tokens = register(client)
    payload = {"refresh_token": tokens["refresh_token"]}
    client.post(
        "/api/v1/auth/logout",
        json=payload,
        headers={"Authorization": f"Bearer {tokens['access_token']}"},
    )

    refresh = client.post("/api/v1/auth/refresh", json=payload)

    assert refresh.status_code == 401


def test_token_revoked_by_replay_detection_gets_no_grace(
    client: TestClient,
    db_session: Session,
) -> None:
    original = register(client)
    rotated = _refresh(client, original["refresh_token"]).json()
    current = _refresh(client, rotated["refresh_token"]).json()
    _backdate_revocation(db_session, original["refresh_token"], seconds=121)
    _refresh(client, original["refresh_token"])

    # The current token was revoked moments ago, but by replay detection, not rotation.
    retry = _refresh(client, current["refresh_token"])

    assert retry.status_code == 401


def test_replay_detection_ends_the_grace_of_recent_rotations(
    client: TestClient,
    db_session: Session,
) -> None:
    first = register(client)
    second = client.post(
        "/api/v1/auth/refresh",
        json={"refresh_token": first["refresh_token"]},
    ).json()
    client.post("/api/v1/auth/refresh", json={"refresh_token": second["refresh_token"]})
    _backdate_revocation(db_session, first["refresh_token"], seconds=121)

    replay = client.post("/api/v1/auth/refresh", json={"refresh_token": first["refresh_token"]})
    # Rotated seconds ago, so it would be inside the grace without replay detection.
    recent = client.post("/api/v1/auth/refresh", json={"refresh_token": second["refresh_token"]})

    assert replay.status_code == 401
    assert recent.status_code == 401


def test_logout_ends_the_grace_of_the_token_it_replaced(client: TestClient) -> None:
    original = register(client)
    rotated = client.post(
        "/api/v1/auth/refresh",
        json={"refresh_token": original["refresh_token"]},
    ).json()
    client.post(
        "/api/v1/auth/logout",
        json={"refresh_token": rotated["refresh_token"]},
        headers={"Authorization": f"Bearer {rotated['access_token']}"},
    )

    retry = client.post(
        "/api/v1/auth/refresh",
        json={"refresh_token": original["refresh_token"]},
    )

    assert retry.status_code == 401


def test_refresh_falls_back_to_cookie(client: TestClient) -> None:
    original = register(client)

    response = client.post("/api/v1/auth/refresh")

    assert response.status_code == 200
    assert response.json()["refresh_token"] != original["refresh_token"]


def test_expired_refresh_token_is_rejected(
    client: TestClient,
    db_session: Session,
) -> None:
    register(client)
    user_id = db_session.scalar(select(User.id).where(User.email == "deniz@example.com"))
    assert user_id is not None
    raw_token = "expired-refresh-token"
    db_session.add(
        RefreshToken(
            user_id=user_id,
            token_hash=hash_refresh_token(raw_token),
            expires_at=datetime.now(UTC) - timedelta(seconds=1),
            revoked_at=None,
        )
    )
    db_session.commit()

    response = client.post(
        "/api/v1/auth/refresh",
        json={"refresh_token": raw_token},
    )

    assert response.status_code == 401
    assert response.json()["code"] == "invalid_token"


def test_logout_requires_bearer_and_is_idempotent(client: TestClient) -> None:
    tokens = register(client)
    payload = {"refresh_token": tokens["refresh_token"]}

    unauthorized = client.post("/api/v1/auth/logout", json=payload)
    first = client.post(
        "/api/v1/auth/logout",
        headers={"Authorization": f"Bearer {tokens['access_token']}"},
    )
    second = client.post(
        "/api/v1/auth/logout",
        json=payload,
        headers={"Authorization": f"Bearer {tokens['access_token']}"},
    )
    refresh = client.post("/api/v1/auth/refresh", json=payload)

    assert unauthorized.status_code == 401
    assert unauthorized.headers["www-authenticate"] == "Bearer"
    assert first.status_code == 204
    assert second.status_code == 204
    assert "refresh_token=" in first.headers["set-cookie"]
    assert "Max-Age=0" in first.headers["set-cookie"]
    assert refresh.status_code == 401


def test_logout_does_not_revoke_another_users_token(client: TestClient) -> None:
    first_user = register(client)
    second_user = register(
        client,
        email="second@example.com",
        password="second-password",
    )

    response = client.post(
        "/api/v1/auth/logout",
        json={"refresh_token": second_user["refresh_token"]},
        headers={"Authorization": f"Bearer {first_user['access_token']}"},
    )
    still_valid = client.post(
        "/api/v1/auth/refresh",
        json={"refresh_token": second_user["refresh_token"]},
    )

    assert response.status_code == 204
    assert still_valid.status_code == 200
