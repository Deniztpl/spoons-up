from datetime import date, datetime, time
from typing import Annotated, Self

from pydantic import (
    AfterValidator,
    BaseModel,
    ConfigDict,
    Field,
    field_serializer,
    field_validator,
    model_validator,
)

from app.models import RoutineSlot


def _strip_title(value: str) -> str:
    return value.strip()


RoutineTitle = Annotated[
    str,
    AfterValidator(_strip_title),
    Field(min_length=1),
]
ResourceId = Annotated[str, Field(pattern=r"^[0-9]+$")]
DayStart = Annotated[str, Field(pattern=r"^([01][0-9]|2[0-3]):[0-5][0-9]$")]


class CreateRoutineItemRequest(BaseModel):
    title: RoutineTitle
    slot: RoutineSlot | None = None
    parent_id: ResourceId | None = None

    @model_validator(mode="after")
    def require_slot_or_parent(self) -> Self:
        if (self.slot is None) == (self.parent_id is None):
            raise ValueError("Send exactly one of slot and parent_id")
        return self


class UpdateRoutineItemRequest(BaseModel):
    title: RoutineTitle | None = None
    slot: RoutineSlot | None = None
    position: Annotated[int, Field(ge=1)] | None = None

    @field_validator("title", "slot", "position")
    @classmethod
    def reject_explicit_null(cls, value: object) -> object:
        if value is None:
            raise ValueError("Field cannot be null")
        return value


class CheckRoutineItemRequest(BaseModel):
    date: date


class UpdateRoutineSettingsRequest(BaseModel):
    day_start: DayStart


class RoutineItemResponse(BaseModel):
    model_config = ConfigDict(
        from_attributes=True,
        coerce_numbers_to_str=True,
    )

    id: str
    parent_id: str | None
    title: str
    slot: RoutineSlot | None
    position: int
    created_on: date


class RoutineCheckResponse(BaseModel):
    model_config = ConfigDict(
        from_attributes=True,
        coerce_numbers_to_str=True,
    )

    item_id: str
    date: date
    checked_at: datetime


class RoutineSettingsResponse(BaseModel):
    day_start: time

    @field_serializer("day_start")
    def serialize_day_start(self, value: time) -> str:
        return value.strftime("%H:%M")


class RoutineSubItemView(BaseModel):
    id: str
    title: str
    position: int
    checked: bool


class RoutineItemView(BaseModel):
    id: str
    title: str
    position: int
    checked: bool
    sub_items: list[RoutineSubItemView]


class RoutineSlotView(BaseModel):
    slot: RoutineSlot
    done: int
    total: int
    items: list[RoutineItemView]


class RoutineDayStat(BaseModel):
    date: date
    percent: int | None


class RoutineSlotStat(BaseModel):
    slot: RoutineSlot
    last_7: int | None
    last_30: int | None


class RoutineItemStat(BaseModel):
    id: str
    title: str
    slot: RoutineSlot
    last_7: int | None
    last_30: int | None


class RoutineStats(BaseModel):
    days: list[RoutineDayStat]
    last_7: int | None
    last_30: int | None
    slots: list[RoutineSlotStat]
    items: list[RoutineItemStat]


class RoutinesResponse(BaseModel):
    date: date
    day_start: time
    slots: list[RoutineSlotView]
    stats: RoutineStats

    @field_serializer("day_start")
    def serialize_day_start(self, value: time) -> str:
        return value.strftime("%H:%M")
