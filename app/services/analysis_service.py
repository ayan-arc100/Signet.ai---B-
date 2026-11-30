from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.exceptions import ApiError
from app.models.project import Project
from app.models.report import Report
from app.schemas.analysis import AnalysisSchema
from app.schemas.job import JobSchema
from app.schemas.recipient import RecipientInput
from app.services.job_service import JobService
from app.workers.analyze_report import enqueue_analyze_report


class AnalysisService:
    def __init__(self) -> None:
        self.job_service = JobService()

    async def analyze_report(
        self,
        db: AsyncSession,
        project_id: str,
        workspace_id: str,
        recipient: RecipientInput,
    ) -> JobSchema[AnalysisSchema]:
        # 1. Project must exist and belong to workspace
        stmt = select(Project).where(Project.id == project_id, Project.workspace_id == workspace_id)
        res = await db.execute(stmt)
        project = res.scalar_one_or_none()
        if not project:
            raise ApiError("NOT_FOUND", f"Project '{project_id}' not found", status=404)

        # 2. Project must have an uploaded/parsed report
        report_stmt = select(Report).where(Report.project_id == project_id)
        report_res = await db.execute(report_stmt)
        report = report_res.scalar_one_or_none()
        if not report:
            raise ApiError(
                "INCOMPLETE_PROJECT",
                "A report must be uploaded before analysis can be generated",
                status=400,
            )

        # 3. Mark project status as 'analysing' while job is in progress
        project.status = "analysing"
        await db.commit()

        # 4. Create background Job record
        job = await self.job_service.create_job(
            db=db,
            workspace_id=workspace_id,
            project_id=project_id,
            kind="analysis",
            stage="Reading report context",
        )

        # 5. Enqueue background analysis worker
        recipient_dict = recipient.model_dump()
        enqueue_analyze_report(
            job_id=job.id,
            project_id=project_id,
            recipient_data=recipient_dict,
        )

        # 6. Return Job<Analysis> envelope
        return JobSchema[AnalysisSchema](
            id=job.id,
            kind="analysis",
            status="queued",
            progress=0,
            stage="Reading report context",
            result=None,
            error=None,
            started_at=job.started_at.isoformat(),
            finished_at=None,
        )

