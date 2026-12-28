import logging
from collections.abc import Generator

from fastapi import Depends, Request

from app.api.deps.auth import CurrentUserDependency
from app.api.deps.services import ReminderServiceDependency

logger = logging.getLogger(__name__)


def sync_reminders_after_write(
    request: Request,
    current_user: CurrentUserDependency,
    reminder_service: ReminderServiceDependency,
) -> Generator[None, None, None]:
    yield
    if request.method == "GET":
        return
    try:
        reminder_service.sync(user_id=current_user.id, is_after_write=True)
    except Exception:
        # The write is already committed; the hourly job repairs its reminders.
        logger.exception("Reminders were not synced after a write")


# For the routers whose writes can change what is due. Function scope ends it before the
# response is sent, because a Vercel Function may stop once it has answered.
SYNC_REMINDERS = Depends(sync_reminders_after_write, scope="function")
