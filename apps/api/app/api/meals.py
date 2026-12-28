from datetime import date
from typing import Annotated

from fastapi import APIRouter, Path, Query, Response, status

from app.api.deps.auth import CurrentUserDependency
from app.api.deps.reminders import SYNC_REMINDERS
from app.api.deps.services import MealServiceDependency
from app.schemas.errors import ErrorResponse, ValidationErrorResponse
from app.schemas.meals import (
    CheckMealRequest,
    CreateMealRequest,
    MealEntryResponse,
    MealResponse,
    MealsResponse,
    UpdateMealRequest,
)

router = APIRouter(prefix="/meals", tags=["meals"], dependencies=[SYNC_REMINDERS])

READ_RESPONSES = {
    401: {"model": ErrorResponse},
    404: {"model": ErrorResponse},
    422: {"model": ValidationErrorResponse},
}
MealIdPath = Annotated[str, Path(pattern=r"^[0-9]+$")]


@router.get(
    "",
    response_model=MealsResponse,
    responses={401: {"model": ErrorResponse}, 422: {"model": ValidationErrorResponse}},
)
def get_meals(
    current_user: CurrentUserDependency,
    meal_service: MealServiceDependency,
    target_date: Annotated[date | None, Query(alias="date")] = None,
) -> MealsResponse:
    return meal_service.get_day(user_id=current_user.id, target_date=target_date)


@router.post(
    "",
    response_model=MealResponse,
    status_code=status.HTTP_201_CREATED,
    responses={401: {"model": ErrorResponse}, 422: {"model": ValidationErrorResponse}},
)
def create_meal(
    payload: CreateMealRequest,
    current_user: CurrentUserDependency,
    meal_service: MealServiceDependency,
) -> MealResponse:
    return meal_service.create(payload, user_id=current_user.id)


@router.patch("/{meal_id}", response_model=MealResponse, responses=READ_RESPONSES)
def update_meal(
    meal_id: MealIdPath,
    payload: UpdateMealRequest,
    current_user: CurrentUserDependency,
    meal_service: MealServiceDependency,
) -> MealResponse:
    return meal_service.update(payload, meal_id=int(meal_id), user_id=current_user.id)


@router.delete(
    "/{meal_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    response_class=Response,
    responses=READ_RESPONSES,
)
def delete_meal(
    meal_id: MealIdPath,
    current_user: CurrentUserDependency,
    meal_service: MealServiceDependency,
) -> None:
    meal_service.delete(meal_id=int(meal_id), user_id=current_user.id)


@router.post(
    "/{meal_id}/check",
    response_model=MealEntryResponse,
    status_code=status.HTTP_201_CREATED,
    responses=READ_RESPONSES | {409: {"model": ErrorResponse}},
)
def check_meal(
    meal_id: MealIdPath,
    payload: CheckMealRequest,
    current_user: CurrentUserDependency,
    meal_service: MealServiceDependency,
) -> MealEntryResponse:
    return meal_service.check(payload, meal_id=int(meal_id), user_id=current_user.id)


@router.delete(
    "/{meal_id}/check",
    status_code=status.HTTP_204_NO_CONTENT,
    response_class=Response,
    responses=READ_RESPONSES,
)
def uncheck_meal(
    meal_id: MealIdPath,
    current_user: CurrentUserDependency,
    meal_service: MealServiceDependency,
    target_date: Annotated[date, Query(alias="date")],
) -> None:
    meal_service.uncheck(
        meal_id=int(meal_id),
        user_id=current_user.id,
        target_date=target_date,
    )
