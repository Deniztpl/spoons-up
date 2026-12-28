from collections.abc import Iterable
from datetime import date, time

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.models import Meal, MealEntry


class MealRepository:
    def __init__(self, session: Session) -> None:
        self.session = session

    def list_for_user(self, *, user_id: int) -> list[Meal]:
        query = select(Meal).where(Meal.user_id == user_id).order_by(Meal.start_time, Meal.id)
        return list(self.session.scalars(query))

    def get_for_user(self, *, meal_id: int, user_id: int) -> Meal | None:
        return self.session.scalar(select(Meal).where(Meal.id == meal_id, Meal.user_id == user_id))

    def list_eaten(self, *, user_id: int, dates: Iterable[date]) -> set[tuple[int, date]]:
        """The meals eaten on the given days, as meal ID and date."""
        query = (
            select(MealEntry.meal_id, MealEntry.date)
            .join(Meal, MealEntry.meal_id == Meal.id)
            .where(Meal.user_id == user_id, MealEntry.date.in_(dates))
        )
        return {(meal_id, day) for meal_id, day in self.session.execute(query)}

    def create(
        self,
        *,
        user_id: int,
        title: str,
        byweekday: list[int],
        start_time: time,
        duration_minutes: int,
        show_on_calendar: bool,
        notify: bool,
        created_on: date,
    ) -> Meal:
        meal = Meal(
            user_id=user_id,
            title=title,
            byweekday=byweekday,
            start_time=start_time,
            duration_minutes=duration_minutes,
            show_on_calendar=show_on_calendar,
            notify=notify,
            created_on=created_on,
        )
        self.session.add(meal)
        self.session.flush()
        return meal

    def update(
        self,
        *,
        meal: Meal,
        title: str | None,
        byweekday: list[int] | None,
        start_time: time | None,
        duration_minutes: int | None,
        show_on_calendar: bool | None,
        notify: bool | None,
    ) -> Meal:
        if title is not None:
            meal.title = title
        if byweekday is not None:
            meal.byweekday = byweekday
        if start_time is not None:
            meal.start_time = start_time
        if duration_minutes is not None:
            meal.duration_minutes = duration_minutes
        if show_on_calendar is not None:
            meal.show_on_calendar = show_on_calendar
        if notify is not None:
            meal.notify = notify
        self.session.flush()
        return meal

    def delete(self, *, meal: Meal) -> None:
        self.session.delete(meal)

    def create_entry(self, *, meal_id: int, date: date) -> MealEntry:
        entry = MealEntry(meal_id=meal_id, date=date)
        self.session.add(entry)
        self.session.flush()
        return entry

    def delete_entry(self, *, meal_id: int, date: date) -> None:
        self.session.execute(
            delete(MealEntry).where(MealEntry.meal_id == meal_id, MealEntry.date == date)
        )
