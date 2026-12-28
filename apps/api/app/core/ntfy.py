import logging
from datetime import datetime
from functools import cache
from typing import Any
from urllib.parse import quote, urlsplit

import httpx

from app.core.config.app import settings

# A write waits for ntfy before it answers, so an unreachable server must give up quickly.
REQUEST_TIMEOUT_SECONDS = 3

# httpx logs the URL of every request at INFO, and a cancel's URL holds the topic.
logging.getLogger("httpx").setLevel(logging.WARNING)


class NtfyError(Exception):
    """ntfy could not be reached or did not take the message."""


class NtfyClient:
    """Sends to an ntfy server, which holds a message until its time and then notifies the phones
    subscribed to the topic."""

    def __init__(
        self,
        *,
        base_url: str,
        token: str = "",
        transport: httpx.BaseTransport | None = None,
    ) -> None:
        self.base_url = base_url.rstrip("/")
        self._headers = {"Authorization": f"Bearer {token}"} if token else {}
        self._client = httpx.Client(
            base_url=self.base_url,
            timeout=REQUEST_TIMEOUT_SECONDS,
            transport=transport,
        )

    def publish(
        self,
        *,
        topic: str,
        title: str,
        message: str,
        priority: int,
        click: str | None = None,
        sequence_id: str | None = None,
        deliver_at: datetime | None = None,
    ) -> None:
        """Sends a message now or, with `deliver_at`, hands it over until then. A message with
        the same `sequence_id` that is still held is replaced."""
        body: dict[str, Any] = {
            "topic": topic,
            "title": title,
            "message": message,
            "priority": priority,
        }
        if click is not None:
            body["click"] = click
        if sequence_id is not None:
            body["sequence_id"] = sequence_id
        if deliver_at is not None:
            body["delay"] = str(int(deliver_at.timestamp()))
        self._send("POST", "/", json=body)

    def cancel(self, *, topic: str, sequence_id: str) -> None:
        self._send("DELETE", f"/{topic}/{sequence_id}")

    def subscribe_url(self, *, topic: str, name: str) -> str:
        """The link that subscribes the ntfy app on the phone it is opened on."""
        server = urlsplit(self.base_url)
        url = f"ntfy://{server.netloc}/{topic}?display={quote(name)}"
        return url if server.scheme == "https" else f"{url}&secure=false"

    def _send(self, method: str, path: str, *, json: dict[str, Any] | None = None) -> None:
        # httpx names the URL in its errors, and a cancel's URL holds the topic: neither may
        # reach the logs. A token pasted with an invisible character does not fit in a header.
        try:
            response = self._client.request(method, path, json=json, headers=self._headers)
        except (httpx.HTTPError, UnicodeEncodeError) as error:
            raise NtfyError(f"ntfy could not be reached: {type(error).__name__}") from None
        if not response.is_success:
            raise NtfyError(f"ntfy answered {response.status_code}")


@cache
def get_ntfy_client() -> NtfyClient:
    return NtfyClient(
        base_url=settings.ntfy_base_url,
        token=settings.ntfy_token.get_secret_value(),
    )
