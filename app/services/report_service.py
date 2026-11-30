import os
import uuid
from datetime import UTC, datetime

from fastapi import UploadFile
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.exceptions import ApiError
from app.models.project import Project
from app.models.report import Report
from app.schemas.job import JobSchema
from app.schemas.report import ReportSchema
from app.services.job_service import JobService
from app.storage import get_storage

# Frontend permits 25MB, BACKEND_PROCESS.md permits up to 50MB. Max cap 50MB.
ALLOWED_TYPES = {
    "application/pdf",
    "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
}
MAX_SIZE_BYTES = 50 * 1024 * 1024


class ReportService:
    def __init__(self) -> None:
        self.storage = get_storage()
        self.job_service = JobService()

    async def upload_report(
        self,
        db: AsyncSession,
        project_id: str,
        workspace_id: str,
        file: UploadFile,
    ) -> JobSchema[ReportSchema]:
        # 1. Verify project exists and belongs to workspace
        stmt = select(Project).where(Project.id == project_id, Project.workspace_id == workspace_id)
        res = await db.execute(stmt)
        project = res.scalar_one_or_none()
        if not project:
            raise ApiError("NOT_FOUND", f"Project '{project_id}' not found", status=404)

        # 2. Validate file type and extension
        filename = file.filename or "report.pdf"
        ext = os.path.splitext(filename)[1].lower()
        if ext not in (".pdf", ".docx"):
            raise ApiError("INVALID_FILE_TYPE", "Only PDF and DOCX files are accepted", status=400)

        # Read content and validate size
        content = await file.read()
        if len(content) > MAX_SIZE_BYTES:
            raise ApiError("FILE_TOO_LARGE", "Maximum file size is 50 MB", status=400)

        file_type = "pdf" if ext == ".pdf" else "docx"

        # 3. Store file
        file_id = str(uuid.uuid4())
        storage_key = f"reports/{project_id}/{file_id}{ext}"
        storage_url = await self.storage.upload(
            storage_key,
            content,
            file.content_type or "application/octet-stream",
        )

        # 4. Create or replace Report record
        report_stmt = select(Report).where(Report.project_id == project_id)
        report_res = await db.execute(report_stmt)
        report = report_res.scalar_one_or_none()

        if report:
            report.file_name = filename
            report.file_type = file_type
            report.size_bytes = len(content)
            report.page_count = None
            report.status = "uploading"
            report.excerpt = None
            report.storage_url = storage_url
            report.uploaded_at = datetime.now(UTC)
        else:
            report = Report(
                id=str(uuid.uuid4()),
                project_id=project_id,
                file_name=filename,
                file_type=file_type,
                size_bytes=len(content),
                page_count=None,
                status="uploading",
                excerpt=None,
                storage_url=storage_url,
                uploaded_at=datetime.now(UTC),
            )
            db.add(report)

        await db.commit()
        await db.refresh(report)

        # 5. Create background job
        job = await self.job_service.create_job(
            db=db,
            workspace_id=workspace_id,
            project_id=project_id,
            kind="parse",
            stage="Queued",
        )

        # 6. Enqueue parse worker
        from app.workers.parse_report import enqueue_parse_report

        local_file_path = str(self.storage._resolve(storage_key))
        enqueue_parse_report(
            job_id=job.id,
            project_id=project_id,
            report_id=report.id,
            file_path=local_file_path,
        )

        # 7. Return initial Job envelope
        return JobSchema[ReportSchema](
            id=job.id,
            kind="parse",
            status="queued",
            progress=0,
            stage="Queued",
            result=None,
            error=None,
            started_at=job.started_at.isoformat(),
            finished_at=None,
        )

