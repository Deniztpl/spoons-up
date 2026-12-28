from sqlalchemy.orm import Session

from app.core.errors import NotFoundError
from app.models import Block
from app.repositories.blocks import BlockRepository
from app.schemas.blocks import BlockResponse, CreateBlockRequest, UpdateBlockRequest


class BlockService:
    def __init__(self, session: Session, block_repository: BlockRepository) -> None:
        self.session = session
        self.block_repository = block_repository

    def create(self, payload: CreateBlockRequest, *, user_id: int) -> BlockResponse:
        with self.session.begin():
            block = self.block_repository.create(
                user_id=user_id,
                title=payload.title,
                byweekday=payload.byweekday,
                start_time=payload.start_time,
                duration_minutes=payload.duration_minutes,
                notify=payload.notify,
            )
            response = BlockResponse.model_validate(block)
        return response

    def update(
        self,
        payload: UpdateBlockRequest,
        *,
        block_id: int,
        user_id: int,
    ) -> BlockResponse:
        with self.session.begin():
            block = self._get_owned_block(block_id=block_id, user_id=user_id)
            self.block_repository.update(
                block=block,
                title=payload.title,
                byweekday=payload.byweekday,
                start_time=payload.start_time,
                duration_minutes=payload.duration_minutes,
                notify=payload.notify,
            )
            response = BlockResponse.model_validate(block)
        return response

    def delete(self, *, block_id: int, user_id: int) -> None:
        with self.session.begin():
            block = self._get_owned_block(block_id=block_id, user_id=user_id)
            self.block_repository.delete(block=block)

    def _get_owned_block(self, *, block_id: int, user_id: int) -> Block:
        block = self.block_repository.get_for_user(block_id=block_id, user_id=user_id)
        if block is None:
            raise NotFoundError
        return block
