from typing import Annotated, Any

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.dependencies import get_current_workspace_id, get_db
from app.schemas.job import JobSchema
from app.services.job_service import JobService

router = APIRouter(prefix="/jobs", tags=["jobs"])
job_service = JobService()


@router.get("/{id}", response_model=JobSchema[Any])
async def get_job(
    id: str,
    db: Annotated[AsyncSession, Depends(get_db)],
    workspace_id: Annotated[str, Depends(get_current_workspace_id)],
) -> JobSchema[Any]:
    return await job_service.get_job(db, id, workspace_id)


@router.post("/{id}/cancel", response_model=JobSchema[Any])
async def cancel_job(
    id: str,
    db: Annotated[AsyncSession, Depends(get_db)],
    workspace_id: Annotated[str, Depends(get_current_workspace_id)],
) -> JobSchema[Any]:
    return await job_service.cancel_job(db, id, workspace_id)

