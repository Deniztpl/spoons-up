import secrets

from sqlalchemy.orm import Session

from app.core.errors import NotificationsOffError, NotificationsUnavailableError
from app.core.ntfy import NtfyClient, NtfyError
from app.models.notification import DEFAULT_TASK_REMINDER_MINUTES
from app.repositories.notifications import NotificationRepository
from app.schemas.notifications import NotificationsResponse, UpdateNotificationsRequest
from app.services.reminders import ALARM_PRIORITY, ReminderService

TOPIC_PREFIX = "spoons-up-"
SUBSCRIPTION_NAME = "Spoons Up"


class NotificationService:
    def __init__(
        self,
        session: Session,
        notification_repository: NotificationRepository,
        reminder_service: ReminderService,
        ntfy_client: NtfyClient,
    ) -> None:
        self.session = session
        self.notification_repository = notification_repository
        self.reminder_service = reminder_service
        self.ntfy_client = ntfy_client

    def get(self, *, user_id: int) -> NotificationsResponse:
        with self.session.begin():
            settings = self.notification_repository.get_settings(user_id=user_id)
            if settings is None:
                return NotificationsResponse(
                    enabled=False,
                    topic=None,
                    subscribe_url=None,
                    task_reminder_minutes=DEFAULT_TASK_REMINDER_MINUTES,
                    has_failed=False,
                )
            return NotificationsResponse(
                enabled=settings.enabled,
                topic=settings.topic,
                subscribe_url=self.ntfy_client.subscribe_url(
                    topic=settings.topic,
                    name=SUBSCRIPTION_NAME,
                ),
                task_reminder_minutes=settings.task_reminder_minutes,
                has_failed=settings.failed_at is not None,
            )

    def update(
        self,
        payload: UpdateNotificationsRequest,
        *,
        user_id: int,
    ) -> NotificationsResponse:
        with self.session.begin():
            self.notification_repository.create_settings_if_missing(
                user_id=user_id,
                topic=f"{TOPIC_PREFIX}{secrets.token_hex(16)}",
            )
            settings = self.notification_repository.get_settings_and_lock(user_id=user_id)
            self.notification_repository.update_settings(
                settings=settings,
                enabled=payload.enabled,
                app_url=payload.app_url,
                task_reminder_minutes=payload.task_reminder_minutes,
                update_task_reminder_minutes="task_reminder_minutes" in payload.model_fields_set,
            )
        self.reminder_service.sync(user_id=user_id)
        return self.get(user_id=user_id)

    def send_test(self, *, user_id: int) -> None:
        with self.session.begin():
            settings = self.notification_repository.get_settings(user_id=user_id)
            if settings is None or not settings.enabled:
                raise NotificationsOffError
            topic = settings.topic
        try:
            self.ntfy_client.publish(
                topic=topic,
                title="Spoons Up",
                message="Notifications work. Tasks and blocks arrive like this one.",
                priority=ALARM_PRIORITY,
            )
        except NtfyError as error:
            raise NotificationsUnavailableError from error
