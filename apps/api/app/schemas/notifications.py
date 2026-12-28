from typing import Annotated

from pydantic import AfterValidator, BaseModel, Field, field_validator


def _strip_slash(value: str) -> str:
    return value.rstrip("/")


AppUrl = Annotated[
    str,
    Field(max_length=200, pattern=r"^https?://[^/?#\s]+/?$"),
    AfterValidator(_strip_slash),
]
ReminderMinutes = Annotated[int, Field(ge=0, le=60)]


class UpdateNotificationsRequest(BaseModel):
    enabled: bool | None = None
    # The web client sends its own origin.
    app_url: AppUrl | None = None
    # Null turns reminders for tasks off.
    task_reminder_minutes: ReminderMinutes | None = None

    @field_validator("enabled", "app_url")
    @classmethod
    def reject_explicit_null(cls, value: object) -> object:
        if value is None:
            raise ValueError("Field cannot be null")
        return value


class NotificationsResponse(BaseModel):
    enabled: bool
    # Null until notifications are turned on for the first time.
    topic: str | None
    subscribe_url: str | None
    task_reminder_minutes: int | None
    # Whether ntfy refused reminders that are still to be sent again.
    has_failed: bool
