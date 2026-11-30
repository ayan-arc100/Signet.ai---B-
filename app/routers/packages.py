from typing import Annotated

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.dependencies import get_current_workspace_id, get_db
from app.schemas.job import JobSchema
from app.schemas.package import PackageSchema
from app.services.package_service import PackageService

router = APIRouter(prefix="/packages", tags=["packages"])
package_service = PackageService()


@router.get("", response_model=list[PackageSchema])
async def list_packages(
    session: Annotated[AsyncSession, Depends(get_db)],
    workspace_id: Annotated[str, Depends(get_current_workspace_id)],
) -> list[PackageSchema]:
    return await package_service.list_packages(db=session, workspace_id=workspace_id)


@router.get("/{id}", response_model=PackageSchema)
async def get_package(
    id: str,
    session: Annotated[AsyncSession, Depends(get_db)],
    workspace_id: Annotated[str, Depends(get_current_workspace_id)],
) -> PackageSchema:
    return await package_service.get_package(db=session, package_id=id, workspace_id=workspace_id)


@router.post("/{id}/send", response_model=JobSchema[PackageSchema])
async def send_package(
    id: str,
    session: Annotated[AsyncSession, Depends(get_db)],
    workspace_id: Annotated[str, Depends(get_current_workspace_id)],
) -> JobSchema[PackageSchema]:
    return await package_service.send_package(db=session, package_id=id, workspace_id=workspace_id)

