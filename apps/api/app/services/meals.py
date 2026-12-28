from collections.abc import Iterable
from datetime import date, datetime, timedelta
from decimal import ROUND_HALF_UP, Decimal
from zoneinfo import ZoneInfo

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.errors import AlreadyCheckedError, NotFoundError, ValidationAppError
from app.models import Meal
from app.repositories.meals import MealRepository
from app.repositories.users import UserRepository
from app.schemas.meals import (
    CheckMealRequest,
    CreateMealRequest,
    DayMealResponse,
    MealEntryResponse,
    MealResponse,
    MealsResponse,
    UpdateMealRequest,
)

STATS_DAYS = 30
SHORT_STATS_DAYS = 7


class MealService:
    def __init__(
        self,
        session: Session,
        meal_repository: MealRepository,
        user_repository: UserRepository,
    ) -> None:
        self.session = session
        self.meal_repository = meal_repository
        self.user_repository = user_repository

    def get_day(self, *, user_id: int, target_date: date | None) -> MealsResponse:
        with self.session.begin():
            today = self._today(user_id=user_id)
            day = target_date or today
            if day > today:
                raise ValidationAppError({"date": "Meals are shown up to today"})
            meals = self.meal_repository.list_for_user(user_id=user_id)
            # Newest first and without today, which is not over.
            stats_days = [today - timedelta(days=offset) for offset in range(1, STATS_DAYS + 1)]
            eaten = self.meal_repository.list_eaten(user_id=user_id, dates=[day, *stats_days])
            return MealsResponse(
                date=day,
                today=today,
                meals=[
                    DayMealResponse(
                        **MealResponse.model_validate(meal).model_dump(),
                        eaten=(meal.id, day) in eaten,
                    )
                    for meal in meals
                    if is_planned(meal, day)
                ],
                other_meals=[
                    MealResponse.model_validate(meal) for meal in meals if not is_planned(meal, day)
                ],
                last_7=_percent_eaten(meals, stats_days[:SHORT_STATS_DAYS], eaten),
                last_30=_percent_eaten(meals, stats_days, eaten),
            )

    def create(self, payload: CreateMealRequest, *, user_id: int) -> MealResponse:
        with self.session.begin():
            meal = self.meal_repository.create(
                user_id=user_id,
                title=payload.title,
                byweekday=payload.byweekday,
                start_time=payload.start_time,
                duration_minutes=payload.duration_minutes,
                show_on_calendar=payload.show_on_calendar,
                notify=payload.notify,
                created_on=self._today(user_id=user_id),
            )
            response = MealResponse.model_validate(meal)
        return response

    def update(self, payload: UpdateMealRequest, *, meal_id: int, user_id: int) -> MealResponse:
        with self.session.begin():
            meal = self._get_owned_meal(meal_id=meal_id, user_id=user_id)
            self.meal_repository.update(
                meal=meal,
                title=payload.title,
                byweekday=payload.byweekday,
                start_time=payload.start_time,
                duration_minutes=payload.duration_minutes,
                show_on_calendar=payload.show_on_calendar,
                notify=payload.notify,
            )
            response = MealResponse.model_validate(meal)
        return response

    def delete(self, *, meal_id: int, user_id: int) -> None:
        with self.session.begin():
            meal = self._get_owned_meal(meal_id=meal_id, user_id=user_id)
            self.meal_repository.delete(meal=meal)

    def check(self, payload: CheckMealRequest, *, meal_id: int, user_id: int) -> MealEntryResponse:
        try:
            with self.session.begin():
                meal = self._get_owned_meal(meal_id=meal_id, user_id=user_id)
                if payload.date > self._today(user_id=user_id):
                    raise ValidationAppError({"date": "A meal can be checked up to today"})
                if not is_planned(meal, payload.date):
                    raise ValidationAppError({"date": "This meal is not planned on that day"})
                entry = self.meal_repository.create_entry(meal_id=meal.id, date=payload.date)
                response = MealEntryResponse.model_validate(entry)
        except IntegrityError as exc:
            raise AlreadyCheckedError("Meal is already checked for this day") from exc
        return response

    def uncheck(self, *, meal_id: int, user_id: int, target_date: date) -> None:
        with self.session.begin():
            meal = self._get_owned_meal(meal_id=meal_id, user_id=user_id)
            self.meal_repository.delete_entry(meal_id=meal.id, date=target_date)

    def _today(self, *, user_id: int) -> date:
        user = self.user_repository.get_by_id(user_id)
        if user is None:
            raise NotFoundError
        return datetime.now(ZoneInfo(user.timezone)).date()

    def _get_owned_meal(self, *, meal_id: int, user_id: int) -> Meal:
        meal = self.meal_repository.get_for_user(meal_id=meal_id, user_id=user_id)
        if meal is None:
            raise NotFoundError
        return meal


def is_planned(meal: Meal, day: date) -> bool:
    """Whether a day asks for the meal: one of its weekdays, once it had been added."""
    return meal.created_on <= day and day.isoweekday() in meal.byweekday


def _percent_eaten(
    meals: list[Meal],
    days: Iterable[date],
    eaten: set[tuple[int, date]],
) -> int | None:
    """Eaten meals over planned meals, or None when none was planned."""
    planned = [(meal.id, day) for day in days for meal in meals if is_planned(meal, day)]
    if not planned:
        return None
    ratio = Decimal(sum(meal_day in eaten for meal_day in planned)) * 100 / len(planned)
    return int(ratio.quantize(Decimal(1), rounding=ROUND_HALF_UP))
