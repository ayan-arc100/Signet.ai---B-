import uuid

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.exceptions import ApiError
from app.models.project import Project
from app.models.script import Script
from app.models.video import VideoAsset
from app.schemas.job import JobSchema
from app.schemas.video import VideoAssetSchema, VideoOptionsInput
from app.services.job_service import JobService
from app.workers.generate_video import enqueue_generate_video


class VideoService:
    def __init__(self) -> None:
        self.job_service = JobService()

    async def generate_video(
        self,
        db: AsyncSession,
        project_id: str,
        workspace_id: str,
        opts: VideoOptionsInput,
    ) -> JobSchema[VideoAssetSchema]:
        # 1. Project must exist and belong to workspace
        stmt = select(Project).where(Project.id == project_id, Project.workspace_id == workspace_id)
        res = await db.execute(stmt)
        project = res.scalar_one_or_none()
        if not project:
            raise ApiError("NOT_FOUND", f"Project '{project_id}' not found", status=404)

        # 2. Must have a Script to render video
        script_stmt = select(Script).where(Script.project_id == project_id)
        script_res = await db.execute(script_stmt)
        script = script_res.scalar_one_or_none()
        if not script:
            script_body = (opts.script_text or "").strip()
            if not script_body:
                script_body = "Executive briefing and insights based on your uploaded report."

            script = Script(
                id=str(uuid.uuid4()),
                project_id=project_id,
                body=script_body,
                edited_by_user=False,
            )
            db.add(script)
            await db.commit()

        # 3. Create Job record
        job = await self.job_service.create_job(
            db=db,
            workspace_id=workspace_id,
            project_id=project_id,
            kind="video",
            stage="Preparing script and presets",
        )

        # 4. Create VideoAsset immediately with playback_url=None
        asset_stmt = select(VideoAsset).where(VideoAsset.project_id == project_id)
        asset_res = await db.execute(asset_stmt)
        asset = asset_res.scalar_one_or_none()

        if asset:
            asset.job_id = job.id
            asset.avatar_id = opts.avatar_id
            asset.voice_id = opts.voice_id
            asset.format = opts.format
            asset.captions = opts.captions
            asset.branding_id = opts.branding_id
        else:
            asset = VideoAsset(
                id=str(uuid.uuid4()),
                project_id=project_id,
                job_id=job.id,
                avatar_id=opts.avatar_id,
                voice_id=opts.voice_id,
                format=opts.format,
                captions=opts.captions,
                branding_id=opts.branding_id,
                playback_url=None,
                poster_url=None,
                duration_sec=None,
            )
            db.add(asset)

        project.status = "video_pending"
        await db.commit()
        await db.refresh(asset)

        # 5. Enqueue background video generation worker
        enqueue_generate_video(
            job_id=job.id,
            project_id=project_id,
            video_asset_id=asset.id,
            opts=opts.model_dump(),
        )

        # 6. Return Job<VideoAsset> envelope
        return JobSchema[VideoAssetSchema](
            id=job.id,
            kind="video",
            status="queued",
            progress=0,
            stage="Preparing script and presets",
            result=None,
            error=None,
            started_at=job.started_at.isoformat(),
            finished_at=None,
        )

