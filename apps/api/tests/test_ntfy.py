import json
import logging
from datetime import UTC, datetime

import httpx
import pytest

from app.core.ntfy import NtfyClient, NtfyError

TOPIC = "spoons-up-0123456789abcdef"


def client_answering(
    status_code: int = 200,
    *,
    token: str = "",
    requests: list[httpx.Request] | None = None,
) -> NtfyClient:
    def answer(request: httpx.Request) -> httpx.Response:
        if requests is not None:
            requests.append(request)
        return httpx.Response(status_code, json={})

    return NtfyClient(
        base_url="https://ntfy.example/",
        token=token,
        transport=httpx.MockTransport(answer),
    )


def test_publish_posts_json_to_the_server_root_with_its_delivery_time() -> None:
    requests: list[httpx.Request] = []
    client = client_answering(requests=requests)

    client.publish(
        topic=TOPIC,
        title="Öğle yemeği",
        message="In 5 minutes · 12:30–13:00",
        priority=5,
        click="https://app.example/today",
        sequence_id="task-7-202609241630",
        deliver_at=datetime(2026, 9, 24, 16, 30, tzinfo=UTC),
    )

    [request] = requests
    assert (request.method, str(request.url)) == ("POST", "https://ntfy.example/")
    assert "Authorization" not in request.headers
    assert json.loads(request.content) == {
        "topic": TOPIC,
        "title": "Öğle yemeği",
        "message": "In 5 minutes · 12:30–13:00",
        "priority": 5,
        "click": "https://app.example/today",
        "sequence_id": "task-7-202609241630",
        "delay": "1790267400",
    }


def test_publish_without_a_time_is_sent_at_once_and_uses_the_token() -> None:
    requests: list[httpx.Request] = []
    client = client_answering(token="tk_secret", requests=requests)

    client.publish(topic=TOPIC, title="Spoons Up", message="Test", priority=5)

    [request] = requests
    assert request.headers["Authorization"] == "Bearer tk_secret"
    assert json.loads(request.content) == {
        "topic": TOPIC,
        "title": "Spoons Up",
        "message": "Test",
        "priority": 5,
    }


def test_cancel_deletes_the_held_message() -> None:
    requests: list[httpx.Request] = []

    client_answering(requests=requests).cancel(topic=TOPIC, sequence_id="block-9-202609242030")

    [request] = requests
    assert request.method == "DELETE"
    assert str(request.url) == f"https://ntfy.example/{TOPIC}/block-9-202609242030"


@pytest.mark.parametrize("status_code", [302, 400, 429, 500])
def test_any_answer_but_success_is_an_error(status_code: int) -> None:
    with pytest.raises(NtfyError, match=str(status_code)):
        client_answering(status_code).cancel(topic=TOPIC, sequence_id="task-7-202609241630")


def test_an_unreachable_server_is_an_error_that_does_not_name_the_topic() -> None:
    def refuse(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectTimeout(f"timed out: {request.url}", request=request)

    client = NtfyClient(
        base_url="https://ntfy.example",
        transport=httpx.MockTransport(refuse),
    )

    with pytest.raises(NtfyError) as caught:
        client.cancel(topic=TOPIC, sequence_id="task-7-202609241630")

    assert TOPIC not in str(caught.value)
    assert caught.value.__cause__ is None
    assert caught.value.__suppress_context__


def test_a_token_that_does_not_fit_in_a_header_is_an_error() -> None:
    # Pasted with a zero-width space, which nobody sees.
    client = client_answering(token="tk_secret\u200b")

    with pytest.raises(NtfyError, match="could not be reached"):
        client.publish(topic=TOPIC, title="Spoons Up", message="Test", priority=5)


def test_requests_leave_the_topic_out_of_the_logs(
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    # Alembic's logging setup, run by the database fixture, disables the loggers it finds.
    monkeypatch.setattr(logging.getLogger("httpx"), "disabled", False)

    # A host may log at INFO, as httpx does for each request.
    with caplog.at_level(logging.INFO):
        client_answering().cancel(topic=TOPIC, sequence_id="task-7-202609241630")

    assert TOPIC not in caplog.text


@pytest.mark.parametrize(
    ("base_url", "expected"),
    [
        ("https://ntfy.sh", f"ntfy://ntfy.sh/{TOPIC}?display=Spoons%20Up"),
        (
            "http://192.168.1.10:8080",
            f"ntfy://192.168.1.10:8080/{TOPIC}?display=Spoons%20Up&secure=false",
        ),
    ],
)
def test_subscribe_url_opens_the_ntfy_app(base_url: str, expected: str) -> None:
    assert NtfyClient(base_url=base_url).subscribe_url(topic=TOPIC, name="Spoons Up") == expected
