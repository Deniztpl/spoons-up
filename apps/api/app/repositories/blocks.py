from datetime import time

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Block


class BlockRepository:
    def __init__(self, session: Session) -> None:
        self.session = session

    def list_for_user(self, *, user_id: int) -> list[Block]:
        query = select(Block).where(Block.user_id == user_id).order_by(Block.start_time, Block.id)
        return list(self.session.scalars(query))

    def get_for_user(self, *, block_id: int, user_id: int) -> Block | None:
        return self.session.scalar(
            select(Block).where(Block.id == block_id, Block.user_id == user_id)
        )

    def create(
        self,
        *,
        user_id: int,
        title: str,
        byweekday: list[int],
        start_time: time,
        duration_minutes: int,
        notify: bool,
    ) -> Block:
        block = Block(
            user_id=user_id,
            title=title,
            byweekday=byweekday,
            start_time=start_time,
            duration_minutes=duration_minutes,
            notify=notify,
        )
        self.session.add(block)
        self.session.flush()
        return block

    def update(
        self,
        *,
        block: Block,
        title: str | None,
        byweekday: list[int] | None,
        start_time: time | None,
        duration_minutes: int | None,
        notify: bool | None,
    ) -> Block:
        if title is not None:
            block.title = title
        if byweekday is not None:
            block.byweekday = byweekday
        if start_time is not None:
            block.start_time = start_time
        if duration_minutes is not None:
            block.duration_minutes = duration_minutes
        if notify is not None:
            block.notify = notify
        self.session.flush()
        return block

    def delete(self, *, block: Block) -> None:
        self.session.delete(block)
