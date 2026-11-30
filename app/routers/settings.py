from typing import Annotated

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.dependencies import get_current_workspace_id, get_db
from app.schemas.settings import WorkspaceSettingsPatch, WorkspaceSettingsSchema
from app.services.settings_service import SettingsService

router = APIRouter(prefix="/settings", tags=["settings"])


@router.get("", response_model=WorkspaceSettingsSchema)
async def get_settings(
    session: Annotated[AsyncSession, Depends(get_db)],
    workspace_id: Annotated[str, Depends(get_current_workspace_id)],
) -> WorkspaceSettingsSchema:
    return await SettingsService.get_settings(db=session, workspace_id=workspace_id)


@router.patch("", response_model=WorkspaceSettingsSchema)
async def update_settings(
    patch: WorkspaceSettingsPatch,
    session: Annotated[AsyncSession, Depends(get_db)],
    workspace_id: Annotated[str, Depends(get_current_workspace_id)],
) -> WorkspaceSettingsSchema:
    return await SettingsService.update_settings(
        db=session,
        workspace_id=workspace_id,
        patch=patch,
    )

