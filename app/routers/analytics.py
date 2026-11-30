from typing import Annotated

from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.dependencies import get_current_workspace_id, get_db
from app.schemas.analytics import AnalyticsRange, AnalyticsSummarySchema
from app.services.analytics_service import AnalyticsService

router = APIRouter(prefix="/analytics", tags=["analytics"])


@router.get("", response_model=AnalyticsSummarySchema)
async def get_analytics(
    session: Annotated[AsyncSession, Depends(get_db)],
    workspace_id: Annotated[str, Depends(get_current_workspace_id)],
    range_param: Annotated[
        AnalyticsRange,
        Query(alias="range", description="Time range for analytics summary"),
    ] = "30d",
) -> AnalyticsSummarySchema:
    return await AnalyticsService.get_analytics(
        db=session,
        workspace_id=workspace_id,
        range_param=range_param,
    )

