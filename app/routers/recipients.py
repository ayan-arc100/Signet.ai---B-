from typing import Annotated

from fastapi import APIRouter, Depends, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.dependencies import get_current_workspace_id, get_db
from app.schemas.recipient import RecipientInput, RecipientSchema
from app.services.recipient_service import RecipientService

router = APIRouter(tags=["recipients"])


@router.get("/recipients", response_model=list[RecipientSchema])
async def list_recipients(
    session: Annotated[AsyncSession, Depends(get_db)],
    workspace_id: Annotated[str, Depends(get_current_workspace_id)],
) -> list[RecipientSchema]:
    recipients = await RecipientService.list_saved_recipients(
        session=session,
        workspace_id=workspace_id,
    )
    return [RecipientSchema.model_validate(r) for r in recipients]


@router.post("/recipients", response_model=RecipientSchema, status_code=status.HTTP_201_CREATED)
async def save_recipient(
    input_data: RecipientInput,
    session: Annotated[AsyncSession, Depends(get_db)],
    workspace_id: Annotated[str, Depends(get_current_workspace_id)],
) -> RecipientSchema:
    recipient = await RecipientService.save_recipient(
        session=session,
        workspace_id=workspace_id,
        input_data=input_data,
    )
    return RecipientSchema.model_validate(recipient)


@router.delete("/recipients/{id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_recipient(
    id: str,
    session: Annotated[AsyncSession, Depends(get_db)],
    workspace_id: Annotated[str, Depends(get_current_workspace_id)],
) -> None:
    await RecipientService.delete_recipient(
        session=session,
        workspace_id=workspace_id,
        recipient_id=id,
    )
