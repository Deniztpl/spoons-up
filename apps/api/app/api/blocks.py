from typing import Annotated

from fastapi import APIRouter, Path, Response, status

from app.api.deps.auth import CurrentUserDependency
from app.api.deps.reminders import SYNC_REMINDERS
from app.api.deps.services import BlockServiceDependency
from app.schemas.blocks import BlockResponse, CreateBlockRequest, UpdateBlockRequest
from app.schemas.errors import ErrorResponse, ValidationErrorResponse

router = APIRouter(prefix="/blocks", tags=["blocks"], dependencies=[SYNC_REMINDERS])

READ_RESPONSES = {
    401: {"model": ErrorResponse},
    404: {"model": ErrorResponse},
    422: {"model": ValidationErrorResponse},
}
BlockIdPath = Annotated[str, Path(pattern=r"^[0-9]+$")]


@router.post(
    "",
    response_model=BlockResponse,
    status_code=status.HTTP_201_CREATED,
    responses={401: {"model": ErrorResponse}, 422: {"model": ValidationErrorResponse}},
)
def create_block(
    payload: CreateBlockRequest,
    current_user: CurrentUserDependency,
    block_service: BlockServiceDependency,
) -> BlockResponse:
    return block_service.create(payload, user_id=current_user.id)


@router.patch("/{block_id}", response_model=BlockResponse, responses=READ_RESPONSES)
def update_block(
    block_id: BlockIdPath,
    payload: UpdateBlockRequest,
    current_user: CurrentUserDependency,
    block_service: BlockServiceDependency,
) -> BlockResponse:
    return block_service.update(payload, block_id=int(block_id), user_id=current_user.id)


@router.delete(
    "/{block_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    response_class=Response,
    responses=READ_RESPONSES,
)
def delete_block(
    block_id: BlockIdPath,
    current_user: CurrentUserDependency,
    block_service: BlockServiceDependency,
) -> None:
    block_service.delete(block_id=int(block_id), user_id=current_user.id)
