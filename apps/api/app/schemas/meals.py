import datetime as dt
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


MealTitle = Annotated[
    str,
    AfterValidator(_strip_title),
    Field(min_length=1),
]
MealMinutes = Annotated[int, Field(ge=1, le=1440)]


class CreateMealRequest(BaseModel):
    title: MealTitle
    byweekday: Weekdays
    start_time: LocalTime
    duration_minutes: MealMinutes
    show_on_calendar: bool = True
    notify: bool = True


class UpdateMealRequest(BaseModel):
    title: MealTitle | None = None
    byweekday: Weekdays | None = None
    start_time: LocalTime | None = None
    duration_minutes: MealMinutes | None = None
    show_on_calendar: bool | None = None
    notify: bool | None = None

    @field_validator(
        "title",
        "byweekday",
        "start_time",
        "duration_minutes",
        "show_on_calendar",
        "notify",
    )
    @classmethod
    def reject_explicit_null(cls, value: object) -> object:
        if value is None:
            raise ValueError("Field cannot be null")
        return value


class CheckMealRequest(BaseModel):
    date: dt.date


class MealResponse(BaseModel):
    model_config = ConfigDict(
        from_attributes=True,
        coerce_numbers_to_str=True,
    )

    id: str
    title: str
    byweekday: list[int]
    start_time: dt.time
    duration_minutes: int
    show_on_calendar: bool
    notify: bool
    created_on: dt.date

    @field_serializer("start_time")
    def serialize_start_time(self, value: dt.time) -> str:
        return value.strftime("%H:%M")


class DayMealResponse(MealResponse):
    """A meal on a day that asks for it."""

    eaten: bool


class MealsResponse(BaseModel):
    date: dt.date
    today: dt.date
    # The day's meals in order of time, and the ones it does not ask for.
    meals: list[DayMealResponse]
    other_meals: list[MealResponse]
    last_7: int | None
    last_30: int | None


class MealEntryResponse(BaseModel):
    model_config = ConfigDict(
        from_attributes=True,
        coerce_numbers_to_str=True,
    )

    meal_id: str
    date: dt.date
    eaten_at: dt.datetime
