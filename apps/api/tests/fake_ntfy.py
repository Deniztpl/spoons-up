from dataclasses import dataclass, field
from datetime import datetime

from app.core.ntfy import NtfyError


@dataclass(frozen=True)
class Message:
    topic: str
    title: str
    message: str
    priority: int
    click: str | None
    sequence_id: str | None
    # Null for a message sent at once.
    deliver_at: datetime | None


@dataclass
class FakeNtfy:
    """Stands in for `NtfyClient`: holds scheduled messages the way the server does."""

    published: list[Message] = field(default_factory=list)
    cancelled: list[str] = field(default_factory=list)
    held: dict[str, Message] = field(default_factory=dict)
    # How many more messages it takes before it fails; null never fails.
    accepts: int | None = None
    # Does what it is asked, but its answer never arrives.
    loses_answers: bool = False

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
        self._count_message()
        sent = Message(topic, title, message, priority, click, sequence_id, deliver_at)
        self.published.append(sent)
        if sequence_id is not None:
            self.held.pop(sequence_id, None)
            if deliver_at is not None:
                self.held[sequence_id] = sent
        self._answer()

    def cancel(self, *, topic: str, sequence_id: str) -> None:
        self._count_message()
        self.cancelled.append(sequence_id)
        self.held.pop(sequence_id, None)
        self._answer()

    def subscribe_url(self, *, topic: str, name: str) -> str:
        return f"ntfy://ntfy.test/{topic}?display={name}"

    def _count_message(self) -> None:
        if self.accepts == 0:
            raise NtfyError("ntfy answered 429")
        if self.accepts is not None:
            self.accepts -= 1

    def _answer(self) -> None:
        if self.loses_answers:
            raise NtfyError("ntfy could not be reached: ReadTimeout")
