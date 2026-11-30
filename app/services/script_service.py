from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.exceptions import ApiError
from app.models.analysis import Analysis
from app.models.project import Project
from app.schemas.analysis import AnalysisSchema
from app.schemas.job import JobSchema
from app.schemas.script import ScriptSchema
from app.services.job_service import JobService
from app.workers.generate_script import enqueue_generate_script


class ScriptService:
    def __init__(self) -> None:
        self.job_service = JobService()

    async def generate_script(
        self,
        db: AsyncSession,
        project_id: str,
        workspace_id: str,
        analysis_input: AnalysisSchema | None = None,
        style_id: str | None = None,
    ) -> JobSchema[ScriptSchema]:
        # 1. Project must exist and belong to workspace
        stmt = select(Project).where(Project.id == project_id, Project.workspace_id == workspace_id)
        res = await db.execute(stmt)
        project = res.scalar_one_or_none()
        if not project:
            raise ApiError("NOT_FOUND", f"Project '{project_id}' not found", status=404)

        # 2. Check for analysis: either passed in body or loaded from DB
        analysis_data: dict[str, object] = {}
        if analysis_input:
            analysis_data = analysis_input.model_dump()
        else:
            ana_stmt = select(Analysis).where(Analysis.project_id == project_id)
            ana_res = await db.execute(ana_stmt)
            analysis = ana_res.scalar_one_or_none()
            if not analysis:
                raise ApiError(
                    "INCOMPLETE_PROJECT",
                    "An analysis must be completed before script generation",
                    status=400,
                )
            analysis_data = {
                "id": analysis.id,
                "projectId": analysis.project_id,
                "executiveSummary": analysis.executive_summary,
                "keyInsights": analysis.key_insights,
                "talkingPoints": analysis.talking_points,
                "generatedAt": analysis.generated_at.isoformat(),
                "editedByUser": analysis.edited_by_user,
            }

        # 3. Create background Job record
        job = await self.job_service.create_job(
            db=db,
            workspace_id=workspace_id,
            project_id=project_id,
            kind="script",
            stage="Loading analysis",
        )

        # 4. Enqueue script generation worker
        enqueue_generate_script(
            job_id=job.id,
            project_id=project_id,
            analysis_data=analysis_data,
            style_id=style_id,
        )

        # 5. Return initial Job<Script> envelope
        return JobSchema[ScriptSchema](
            id=job.id,
            kind="script",
            status="queued",
            progress=0,
            stage="Loading analysis",
            result=None,
            error=None,
            started_at=job.started_at.isoformat(),
            finished_at=None,
        )

