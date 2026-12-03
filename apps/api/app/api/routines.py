from datetime import date
from typing import Annotated

from fastapi import APIRouter, Path, Query, Response, status

from app.api.deps.auth import CurrentUserDependency
from app.api.deps.services import RoutineServiceDependency
from app.schemas.errors import ErrorResponse, ValidationErrorResponse
from app.schemas.routines import (
    CheckRoutineItemRequest,
    CreateRoutineItemRequest,
    RoutineCheckResponse,
    RoutineItemResponse,
    RoutineSettingsResponse,
    RoutinesResponse,
    UpdateRoutineItemRequest,
    UpdateRoutineSettingsRequest,
)

router = APIRouter(prefix="/routines", tags=["routines"])

READ_RESPONSES = {
    401: {"model": ErrorResponse},
    404: {"model": ErrorResponse},
    422: {"model": ValidationErrorResponse},
}
ItemIdPath = Annotated[str, Path(pattern=r"^[0-9]+$")]
DateQuery = Annotated[date, Query(alias="date")]


@router.get("", response_model=RoutinesResponse, responses={401: {"model": ErrorResponse}})
def get_routines(
    current_user: CurrentUserDependency,
    routine_service: RoutineServiceDependency,
) -> RoutinesResponse:
    return routine_service.get(user_id=current_user.id)


@router.post(
    "/items",
    response_model=RoutineItemResponse,
    status_code=status.HTTP_201_CREATED,
    responses=READ_RESPONSES,
)
def create_routine_item(
    payload: CreateRoutineItemRequest,
    current_user: CurrentUserDependency,
    routine_service: RoutineServiceDependency,
) -> RoutineItemResponse:
    return routine_service.create_item(payload, user_id=current_user.id)


@router.patch("/items/{item_id}", response_model=RoutineItemResponse, responses=READ_RESPONSES)
def update_routine_item(
    item_id: ItemIdPath,
    payload: UpdateRoutineItemRequest,
    current_user: CurrentUserDependency,
    routine_service: RoutineServiceDependency,
) -> RoutineItemResponse:
    return routine_service.update_item(payload, item_id=int(item_id), user_id=current_user.id)


@router.delete(
    "/items/{item_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    response_class=Response,
    responses=READ_RESPONSES,
)
def delete_routine_item(
    item_id: ItemIdPath,
    current_user: CurrentUserDependency,
    routine_service: RoutineServiceDependency,
) -> None:
    routine_service.delete_item(item_id=int(item_id), user_id=current_user.id)


@router.post(
    "/items/{item_id}/check",
    response_model=RoutineCheckResponse,
    status_code=status.HTTP_201_CREATED,
    responses=READ_RESPONSES | {409: {"model": ErrorResponse}},
)
def check_routine_item(
    item_id: ItemIdPath,
    payload: CheckRoutineItemRequest,
    current_user: CurrentUserDependency,
    routine_service: RoutineServiceDependency,
) -> RoutineCheckResponse:
    return routine_service.check(payload, item_id=int(item_id), user_id=current_user.id)


@router.delete(
    "/items/{item_id}/check",
    status_code=status.HTTP_204_NO_CONTENT,
    response_class=Response,
    responses=READ_RESPONSES,
)
def uncheck_routine_item(
    item_id: ItemIdPath,
    current_user: CurrentUserDependency,
    routine_service: RoutineServiceDependency,
    target_date: DateQuery,
) -> None:
    routine_service.uncheck(
        item_id=int(item_id),
        user_id=current_user.id,
        target_date=target_date,
    )


@router.patch(
    "/settings",
    response_model=RoutineSettingsResponse,
    responses={401: {"model": ErrorResponse}, 422: {"model": ValidationErrorResponse}},
)
def update_routine_settings(
    payload: UpdateRoutineSettingsRequest,
    current_user: CurrentUserDependency,
    routine_service: RoutineServiceDependency,
) -> RoutineSettingsResponse:
    return routine_service.update_settings(payload, user_id=current_user.id)
