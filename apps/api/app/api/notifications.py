from fastapi import APIRouter, Response, status

from app.api.deps.auth import CurrentUserDependency
from app.api.deps.services import NotificationServiceDependency
from app.schemas.errors import ErrorResponse, ValidationErrorResponse
from app.schemas.notifications import NotificationsResponse, UpdateNotificationsRequest

router = APIRouter(prefix="/notifications", tags=["notifications"])


@router.get(
    "",
    response_model=NotificationsResponse,
    responses={401: {"model": ErrorResponse}},
)
def get_notifications(
    current_user: CurrentUserDependency,
    notification_service: NotificationServiceDependency,
) -> NotificationsResponse:
    return notification_service.get(user_id=current_user.id)


@router.patch(
    "",
    response_model=NotificationsResponse,
    responses={401: {"model": ErrorResponse}, 422: {"model": ValidationErrorResponse}},
)
def update_notifications(
    payload: UpdateNotificationsRequest,
    current_user: CurrentUserDependency,
    notification_service: NotificationServiceDependency,
) -> NotificationsResponse:
    return notification_service.update(payload, user_id=current_user.id)


@router.post(
    "/test",
    status_code=status.HTTP_204_NO_CONTENT,
    response_class=Response,
    responses={
        401: {"model": ErrorResponse},
        409: {"model": ErrorResponse},
        503: {"model": ErrorResponse},
    },
)
def send_test_notification(
    current_user: CurrentUserDependency,
    notification_service: NotificationServiceDependency,
) -> None:
    notification_service.send_test(user_id=current_user.id)
