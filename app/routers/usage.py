from typing import Annotated

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.dependencies import get_current_workspace_id, get_db
from app.schemas.usage import UsageSchema
from app.services.usage_service import UsageService

router = APIRouter(prefix="/usage", tags=["usage"])


@router.get("", response_model=UsageSchema)
async def get_usage(
    session: Annotated[AsyncSession, Depends(get_db)],
    workspace_id: Annotated[str, Depends(get_current_workspace_id)],
) -> UsageSchema:
    return await UsageService.get_usage(db=session, workspace_id=workspace_id)

