from datetime import date, time

from pydantic import BaseModel, field_serializer

from app.schemas.blocks import BlockResponse
from app.schemas.today import TodayTaskResponse


class WeekBlockResponse(BaseModel):
    """The part of a block that falls on one day; a block past midnight has one on each day."""

    block_id: str
    title: str
    start_time: time
    duration_minutes: int

    @field_serializer("start_time")
    def serialize_start_time(self, value: time) -> str:
        return value.strftime("%H:%M")


class WeekMealResponse(BaseModel):
    """A meal on a day that asks for it, checked off with the same record as on Nutrition."""

    meal_id: str
    title: str
    start_time: time
    duration_minutes: int
    eaten: bool

    @field_serializer("start_time")
    def serialize_start_time(self, value: time) -> str:
        return value.strftime("%H:%M")


class WeekDayResponse(BaseModel):
    date: date
    tasks: list[TodayTaskResponse]
    blocks: list[WeekBlockResponse]
    meals: list[WeekMealResponse]


class LaterTasksResponse(BaseModel):
    count: int
    items: list[TodayTaskResponse]


class WeekGoalHoursResponse(BaseModel):
    goal_id: str
    area_id: str
    title: str
    # Hours: the weekly target, what is done, and what is still planned from today on.
    target: int
    done: float
    planned: float


class WeekResponse(BaseModel):
    period_start: date
    today: date
    days: list[WeekDayResponse]
    later_tasks: LaterTasksResponse
    goals: list[WeekGoalHoursResponse]
    # The blocks themselves, whose parts the days carry.
    blocks: list[BlockResponse]
