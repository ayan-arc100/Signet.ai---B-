from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.exceptions import ApiError
from app.models.project import Project
from app.models.recipient import Recipient
from app.models.script import Script
from app.models.video import VideoAsset
from app.schemas.email_draft import EmailDraftSchema
from app.schemas.job import JobSchema
from app.services.job_service import JobService
from app.workers.generate_email import enqueue_generate_email


class EmailService:
    def __init__(self) -> None:
        self.job_service = JobService()

    async def generate_email(
        self,
        db: AsyncSession,
        project_id: str,
        workspace_id: str,
    ) -> JobSchema[EmailDraftSchema]:
        # 1. Project must exist and belong to workspace
        stmt = select(Project).where(Project.id == project_id, Project.workspace_id == workspace_id)
        res = await db.execute(stmt)
        project = res.scalar_one_or_none()
        if not project:
            raise ApiError("NOT_FOUND", f"Project '{project_id}' not found", status=404)

        # 2. Project must have recipient, script, and video
        rec_res = await db.execute(select(Recipient).where(Recipient.project_id == project_id))
        recipient = rec_res.scalar_one_or_none()
        if not recipient:
            raise ApiError(
                "INCOMPLETE_PROJECT",
                "Recipient must be specified before email drafting",
                status=400,
            )

        scr_res = await db.execute(select(Script).where(Script.project_id == project_id))
        script = scr_res.scalar_one_or_none()
        if not script:
            raise ApiError(
                "INCOMPLETE_PROJECT",
                "Script must be generated before email drafting",
                status=400,
            )

        vid_res = await db.execute(select(VideoAsset).where(VideoAsset.project_id == project_id))
        video = vid_res.scalar_one_or_none()
        if not video:
            raise ApiError(
                "INCOMPLETE_PROJECT",
                "Video must be initiated before email drafting",
                status=400,
            )

        # 3. Create Job record
        job = await self.job_service.create_job(
            db=db,
            workspace_id=workspace_id,
            project_id=project_id,
            kind="email",
            stage="Loading context",
        )

        # 4. Enqueue background email generation worker
        enqueue_generate_email(job_id=job.id, project_id=project_id)

        # 5. Return initial Job<EmailDraft> envelope
        return JobSchema[EmailDraftSchema](
            id=job.id,
            kind="email",
            status="queued",
            progress=0,
            stage="Loading context",
            result=None,
            error=None,
            started_at=job.started_at.isoformat(),
            finished_at=None,
        )

