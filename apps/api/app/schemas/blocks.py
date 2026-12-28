from datetime import datetime, time
from typing import Annotated

from pydantic import (
    AfterValidator,
    BaseModel,
    ConfigDict,
    Field,
    field_serializer,
    field_validator,
)

from app.schemas.goals import LocalTime, Weekdays


def _strip_title(value: str) -> str:
    return value.strip()


BlockTitle = Annotated[
    str,
    AfterValidator(_strip_title),
    Field(min_length=1),
]
# Any length up to a day: a block is not work, so it is not held to 15-minute steps.
BlockMinutes = Annotated[int, Field(ge=1, le=1440)]


class CreateBlockRequest(BaseModel):
    title: BlockTitle
    byweekday: Weekdays
    start_time: LocalTime
    duration_minutes: BlockMinutes
    notify: bool = True


class UpdateBlockRequest(BaseModel):
    title: BlockTitle | None = None
    byweekday: Weekdays | None = None
    start_time: LocalTime | None = None
    duration_minutes: BlockMinutes | None = None
    notify: bool | None = None

    @field_validator("title", "byweekday", "start_time", "duration_minutes", "notify")
    @classmethod
    def reject_explicit_null(cls, value: object) -> object:
        if value is None:
            raise ValueError("Field cannot be null")
        return value


class BlockResponse(BaseModel):
    model_config = ConfigDict(
        from_attributes=True,
        coerce_numbers_to_str=True,
    )

    id: str
    title: str
    byweekday: list[int]
    start_time: time
    duration_minutes: int
    notify: bool
    created_at: datetime

    @field_serializer("start_time")
    def serialize_start_time(self, value: time) -> str:
        return value.strftime("%H:%M")
