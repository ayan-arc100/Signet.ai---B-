import uuid
from typing import Any

from sqlalchemy import desc, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.exceptions import ApiError
from app.models.analysis import Analysis
from app.models.email_draft import EmailDraft
from app.models.package import Package
from app.models.project import Project
from app.models.recipient import Recipient
from app.models.report import Report
from app.models.video import VideoAsset
from app.schemas.job import JobSchema
from app.schemas.package import PackageSchema
from app.services.job_service import JobService
from app.workers.send_package import enqueue_send_package


class PackageService:
    def __init__(self) -> None:
        self.job_service = JobService()

    def _package_to_schema(self, package: Package) -> PackageSchema:
        return PackageSchema(
            id=package.id,
            project_id=package.project_id,
            recipient=package.recipient_snapshot,
            email=package.email_snapshot,
            video=package.video_snapshot,
            report_attachment=package.report_snapshot,
            approved_at=package.approved_at,
            approved_by=package.approved_by,
            sent_at=package.sent_at,
            status=package.status,  # type: ignore[arg-type]
        )

    async def build_package(
        self,
        db: AsyncSession,
        project_id: str,
        workspace_id: str,
    ) -> PackageSchema:
        # 1. Project must exist and belong to workspace
        stmt = select(Project).where(Project.id == project_id, Project.workspace_id == workspace_id)
        res = await db.execute(stmt)
        project = res.scalar_one_or_none()
        if not project:
            raise ApiError("NOT_FOUND", f"Project '{project_id}' not found", status=404)

        # 2. Check all 5 required assets: report, recipient, analysis, video (with playbackUrl), email
        rep_res = await db.execute(select(Report).where(Report.project_id == project_id))
        report = rep_res.scalar_one_or_none()
        if not report or report.status != "parsed":
            raise ApiError(
                "INCOMPLETE_PROJECT",
                "A parsed report is required before building a package",
                status=400,
            )

        rec_res = await db.execute(select(Recipient).where(Recipient.project_id == project_id))
        recipient = rec_res.scalar_one_or_none()
        if not recipient:
            raise ApiError(
                "INCOMPLETE_PROJECT",
                "Recipient information is required before building a package",
                status=400,
            )

        ana_res = await db.execute(select(Analysis).where(Analysis.project_id == project_id))
        analysis = ana_res.scalar_one_or_none()
        if not analysis:
            raise ApiError(
                "INCOMPLETE_PROJECT",
                "Report analysis is required before building a package",
                status=400,
            )

        vid_res = await db.execute(select(VideoAsset).where(VideoAsset.project_id == project_id))
        video = vid_res.scalar_one_or_none()
        if not video or not video.playback_url:
            raise ApiError(
                "INCOMPLETE_PROJECT",
                "Rendered video with playback URL is required before building a package",
                status=400,
            )

        eml_res = await db.execute(select(EmailDraft).where(EmailDraft.project_id == project_id))
        email = eml_res.scalar_one_or_none()
        if not email:
            raise ApiError(
                "INCOMPLETE_PROJECT",
                "Email draft is required before building a package",
                status=400,
            )

        # 3. Snapshot asset data
        recipient_snapshot: dict[str, Any] = {
            "name": recipient.name,
            "role": recipient.role,
            "company": recipient.company,
            "email": recipient.email,
            "industry": recipient.industry,
            "businessPriorities": recipient.business_priorities,
            "personalisation": recipient.personalisation,
        }

        email_snapshot: dict[str, Any] = {
            "id": email.id,
            "subject": email.subject,
            "greeting": email.greeting,
            "body": email.body,
            "ctaId": email.cta_id,
            "signatureId": email.signature_id,
        }

        video_snapshot: dict[str, Any] = {
            "id": video.id,
            "playbackUrl": video.playback_url,
            "posterUrl": video.poster_url,
            "durationSec": video.duration_sec,
            "format": video.format,
            "captions": video.captions,
        }

        report_snapshot: dict[str, Any] = {
            "id": report.id,
            "fileName": report.file_name,
            "fileType": report.file_type,
            "sizeBytes": report.size_bytes,
            "pageCount": report.page_count,
            "storageUrl": report.storage_url,
        }

        # 4. Upsert Package record
        pkg_res = await db.execute(select(Package).where(Package.project_id == project_id))
        package = pkg_res.scalar_one_or_none()

        if package:
            package.recipient_snapshot = recipient_snapshot
            package.email_snapshot = email_snapshot
            package.video_snapshot = video_snapshot
            package.report_snapshot = report_snapshot
            package.status = "ready"
        else:
            package = Package(
                id=str(uuid.uuid4()),
                project_id=project_id,
                recipient_snapshot=recipient_snapshot,
                email_snapshot=email_snapshot,
                video_snapshot=video_snapshot,
                report_snapshot=report_snapshot,
                status="ready",
            )
            db.add(package)

        project.status = "ready_for_review"
        await db.commit()
        await db.refresh(package)

        return self._package_to_schema(package)

    async def list_packages(
        self,
        db: AsyncSession,
        workspace_id: str,
    ) -> list[PackageSchema]:
        # Only return packages in terminal send state: "sent" and "failed"
        stmt = (
            select(Package)
            .join(Project, Package.project_id == Project.id)
            .where(Project.workspace_id == workspace_id, Package.status.in_(("sent", "failed")))
            .order_by(desc(Package.sent_at))
        )
        res = await db.execute(stmt)
        packages = res.scalars().all()
        return [self._package_to_schema(p) for p in packages]

    async def get_package(
        self,
        db: AsyncSession,
        package_id: str,
        workspace_id: str,
    ) -> PackageSchema:
        stmt = (
            select(Package)
            .join(Project, Package.project_id == Project.id)
            .where(Package.id == package_id, Project.workspace_id == workspace_id)
        )
        res = await db.execute(stmt)
        package = res.scalar_one_or_none()
        if not package:
            raise ApiError("NOT_FOUND", f"Package '{package_id}' not found", status=404)

        return self._package_to_schema(package)

    async def send_package(
        self,
        db: AsyncSession,
        package_id: str,
        workspace_id: str,
    ) -> JobSchema[PackageSchema]:
        stmt = (
            select(Package)
            .join(Project, Package.project_id == Project.id)
            .where(Package.id == package_id, Project.workspace_id == workspace_id)
        )
        res = await db.execute(stmt)
        package = res.scalar_one_or_none()
        if not package:
            raise ApiError("NOT_FOUND", f"Package '{package_id}' not found", status=404)

        # Non-negotiable Rule 2: Must be in 'ready' or 'approved' status
        if package.status not in ("ready", "approved"):
            raise ApiError(
                "CONFLICT",
                f"Package cannot be sent in status '{package.status}'",
                status=409,
            )

        job = await self.job_service.create_job(
            db=db,
            workspace_id=workspace_id,
            project_id=package.project_id,
            kind="send",
            stage="Validating package",
        )

        enqueue_send_package(job_id=job.id, package_id=package.id)

        return JobSchema[PackageSchema](
            id=job.id,
            kind="send",
            status="queued",
            progress=0,
            stage="Validating package",
            result=None,
            error=None,
            started_at=job.started_at.isoformat(),
            finished_at=None,
        )

