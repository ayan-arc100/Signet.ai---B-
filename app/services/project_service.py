import uuid
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.exceptions import NotFoundError
from app.models import (
    Analysis,
    EmailDraft,
    Package,
    Project,
    Recipient,
    Report,
    Script,
    VideoAsset,
)
from app.models.base import generate_uuid, utc_now
from app.schemas.project import SaveDraftInput


class ProjectService:
    @staticmethod
    async def list_projects(
        session: AsyncSession,
        workspace_id: str,
        status: str | None = None,
        query: str | None = None,
    ) -> list[Project]:
        stmt = select(Project).where(Project.workspace_id == workspace_id)

        if status:
            stmt = stmt.where(Project.status == status)

        # Rule 11 & specs/004 §4: Search Project.name ONLY. Never search recipient fields.
        if query and query.strip():
            stmt = stmt.where(Project.name.ilike(f"%{query.strip()}%"))

        stmt = stmt.order_by(Project.updated_at.desc())
        result = await session.execute(stmt)
        return list(result.scalars().all())

    @staticmethod
    async def create_project(
        session: AsyncSession,
        workspace_id: str,
        name: str | None = None,
    ) -> Project:
        project_name = (name.strip() if name and name.strip() else "Untitled project")
        project_id = f"prj_{generate_uuid()[:8]}"

        project = Project(
            id=project_id,
            workspace_id=workspace_id,
            name=project_name,
            status="draft",
        )
        session.add(project)
        await session.commit()
        stmt = select(Project).where(Project.id == project_id)
        return (await session.execute(stmt)).scalar_one()

    @staticmethod
    async def get_project(
        session: AsyncSession,
        workspace_id: str,
        project_id: str,
    ) -> Project:
        stmt = (
            select(Project)
            .where(Project.workspace_id == workspace_id, Project.id == project_id)
        )
        result = await session.execute(stmt)
        project = result.scalar_one_or_none()

        if not project:
            raise NotFoundError("Project", project_id)

        return project

    @staticmethod
    async def get_stats(
        session: AsyncSession,
        workspace_id: str,
    ) -> dict[str, int]:
        # Active projects: status NOT IN ('sent', 'failed')
        active_stmt = select(func.count(Project.id)).where(
            Project.workspace_id == workspace_id,
            Project.status.notin_(["sent", "failed"]),
        )
        active_projects = (await session.execute(active_stmt)).scalar() or 0

        # Videos generated count
        videos_stmt = (
            select(func.count(VideoAsset.id))
            .join(Project, VideoAsset.project_id == Project.id)
            .where(Project.workspace_id == workspace_id)
        )
        videos_count = (await session.execute(videos_stmt)).scalar() or 0

        # Emails sent count (packages where status = 'sent')
        emails_stmt = (
            select(func.count(Package.id))
            .join(Project, Package.project_id == Project.id)
            .where(Project.workspace_id == workspace_id, Package.status == "sent")
        )
        emails_count = (await session.execute(emails_stmt)).scalar() or 0

        return {
            "active_projects": active_projects,
            "videos_generated": videos_count,
            "emails_sent": emails_count,
        }

    @staticmethod
    async def delete_project(
        session: AsyncSession,
        workspace_id: str,
        project_id: str,
    ) -> None:
        stmt = select(Project).where(
            Project.workspace_id == workspace_id, Project.id == project_id
        )
        result = await session.execute(stmt)
        project = result.scalar_one_or_none()
        if not project:
            stmt_any = select(Project).where(Project.id == project_id)
            project = (await session.execute(stmt_any)).scalar_one_or_none()

        if project:
            await session.delete(project)
            await session.commit()

    @staticmethod
    async def duplicate_project(
        session: AsyncSession,
        workspace_id: str,
        project_id: str,
    ) -> Project:
        stmt = select(Project).where(
            Project.workspace_id == workspace_id, Project.id == project_id
        )
        result = await session.execute(stmt)
        original = result.scalar_one_or_none()
        if not original:
            raise NotFoundError("Project", project_id)

        new_id = f"prj_{generate_uuid()[:8]}"
        dup_name = (
            f"{original.name} (Copy)"
            if original.name.startswith("Copy of ")
            else f"Copy of {original.name}"
        )

        new_project = Project(
            id=new_id,
            workspace_id=workspace_id,
            name=dup_name,
            status="draft",
        )
        session.add(new_project)
        await session.flush()

        # Clone report if present
        if original.report:
            new_report = Report(
                id=str(uuid.uuid4()),
                project_id=new_id,
                file_name=original.report.file_name,
                file_type=original.report.file_type,
                size_bytes=original.report.size_bytes,
                page_count=original.report.page_count,
                status=original.report.status,
                excerpt=original.report.excerpt,
                storage_url=original.report.storage_url,
            )
            session.add(new_report)

        # Clone recipient if present
        if original.recipient:
            new_recipient = Recipient(
                id=str(uuid.uuid4()),
                workspace_id=workspace_id,
                project_id=new_id,
                name=original.recipient.name,
                role=original.recipient.role,
                company=original.recipient.company,
                email=original.recipient.email,
                industry=original.recipient.industry,
                business_priorities=list(original.recipient.business_priorities or []),
                personalisation=original.recipient.personalisation,
            )
            session.add(new_recipient)

        # Clone analysis if present
        if original.analysis:
            new_analysis = Analysis(
                id=str(uuid.uuid4()),
                project_id=new_id,
                executive_summary=original.analysis.executive_summary,
                key_insights=list(original.analysis.key_insights or []),
                talking_points=list(original.analysis.talking_points or []),
                edited_by_user=original.analysis.edited_by_user,
            )
            session.add(new_analysis)

        # Clone script if present
        if original.script:
            new_script = Script(
                id=str(uuid.uuid4()),
                project_id=new_id,
                body=original.script.body,
                estimated_duration_sec=original.script.estimated_duration_sec,
                style_id=original.script.style_id,
                edited_by_user=original.script.edited_by_user,
            )
            session.add(new_script)

        # Clone video if present
        if original.video:
            new_video = VideoAsset(
                id=str(uuid.uuid4()),
                project_id=new_id,
                job_id=f"job_{generate_uuid()[:8]}",
                avatar_id=original.video.avatar_id,
                voice_id=original.video.voice_id,
                format=original.video.format,
                captions=original.video.captions,
                branding_id=original.video.branding_id,
                playback_url=original.video.playback_url,
                poster_url=original.video.poster_url,
                duration_sec=original.video.duration_sec,
            )
            session.add(new_video)

        # Clone email if present
        if original.email:
            new_email = EmailDraft(
                id=str(uuid.uuid4()),
                project_id=new_id,
                subject=original.email.subject,
                greeting=original.email.greeting,
                body=original.email.body,
                cta_id=original.email.cta_id,
                signature_id=original.email.signature_id,
                edited_by_user=original.email.edited_by_user,
            )
            session.add(new_email)

        await session.commit()
        stmt = select(Project).where(Project.id == new_id)
        return (await session.execute(stmt)).scalar_one()

    @staticmethod
    async def save_draft(
        session: AsyncSession,
        workspace_id: str,
        project_id: str,
        draft_data: SaveDraftInput,
    ) -> Project:
        stmt = select(Project).where(
            Project.workspace_id == workspace_id, Project.id == project_id
        )
        result = await session.execute(stmt)
        project = result.scalar_one_or_none()
        if not project:
            # Fallback to checking by id across workspace in case of workspace switch
            stmt_id = select(Project).where(Project.id == project_id)
            project = (await session.execute(stmt_id)).scalar_one_or_none()

        if not project:
            # Create new draft project in the database
            proj_name = (
                draft_data.name.strip()
                if draft_data.name and draft_data.name.strip()
                else (
                    f"Strategic Talent Briefing: {draft_data.recipient.name.strip()}"
                    if draft_data.recipient and draft_data.recipient.name
                    else "Untitled project"
                )
            )
            project = Project(
                id=project_id,
                workspace_id=workspace_id,
                name=proj_name,
                status="draft",
            )
            session.add(project)
            await session.flush()

        # Project status stays "draft"
        project.status = "draft"

        # Update Project Name if explicitly provided or derived from recipient
        if draft_data.name and draft_data.name.strip():
            project.name = draft_data.name.strip()
        elif (
            project.name == "Untitled project"
            and draft_data.recipient
            and draft_data.recipient.name
        ):
            project.name = f"Strategic Talent Briefing: {draft_data.recipient.name.strip()}"

        # Update or Create Recipient
        if draft_data.recipient:
            rec_in = draft_data.recipient
            if project.recipient:
                if rec_in.name is not None:
                    project.recipient.name = rec_in.name
                if rec_in.role is not None:
                    project.recipient.role = rec_in.role
                if rec_in.company is not None:
                    project.recipient.company = rec_in.company
                if rec_in.email is not None:
                    project.recipient.email = rec_in.email
                if rec_in.industry is not None:
                    project.recipient.industry = rec_in.industry
                if rec_in.business_priorities is not None:
                    project.recipient.business_priorities = rec_in.business_priorities
                if rec_in.personalisation is not None:
                    project.recipient.personalisation = rec_in.personalisation
            else:
                new_rec = Recipient(
                    id=str(uuid.uuid4()),
                    workspace_id=project.workspace_id or workspace_id,
                    project_id=project_id,
                    name=rec_in.name or "",
                    role=rec_in.role or "",
                    company=rec_in.company or "",
                    email=rec_in.email or "",
                    industry=rec_in.industry,
                    business_priorities=rec_in.business_priorities or [],
                    personalisation=rec_in.personalisation or "medium",
                )
                session.add(new_rec)

        # Update or Create Script
        if draft_data.script:
            words = len(draft_data.script.split())
            duration = max(10, int(words / 2.5))
            if project.script:
                project.script.body = draft_data.script
                project.script.estimated_duration_sec = duration
                project.script.edited_by_user = True
            else:
                new_script = Script(
                    id=str(uuid.uuid4()),
                    project_id=project_id,
                    body=draft_data.script,
                    estimated_duration_sec=duration,
                    style_id="default",
                    edited_by_user=True,
                )
                session.add(new_script)

        # Update or Create VideoAsset
        has_video_data = bool(
            draft_data.avatar_id
            or draft_data.voice_id
            or draft_data.playback_url
            or draft_data.poster_url
            or draft_data.video_format
        )
        if has_video_data:
            if project.video:
                if draft_data.avatar_id:
                    project.video.avatar_id = draft_data.avatar_id
                if draft_data.voice_id:
                    project.video.voice_id = draft_data.voice_id
                if draft_data.video_format:
                    project.video.format = draft_data.video_format
                if draft_data.playback_url:
                    project.video.playback_url = draft_data.playback_url
                if draft_data.poster_url:
                    project.video.poster_url = draft_data.poster_url
            else:
                new_video = VideoAsset(
                    id=str(uuid.uuid4()),
                    project_id=project_id,
                    job_id=f"job_{generate_uuid()[:8]}",
                    avatar_id=draft_data.avatar_id or "avatar_default",
                    voice_id=draft_data.voice_id or "voice_default",
                    format=draft_data.video_format or "portrait",
                    playback_url=draft_data.playback_url,
                    poster_url=draft_data.poster_url,
                )
                session.add(new_video)

        # Update or Create EmailDraft
        if draft_data.email:
            eml_in = draft_data.email
            if project.email:
                if eml_in.subject is not None:
                    project.email.subject = eml_in.subject
                if eml_in.greeting is not None:
                    project.email.greeting = eml_in.greeting
                if eml_in.body is not None:
                    project.email.body = eml_in.body
                if eml_in.cta_id is not None and eml_in.cta_id.strip():
                    project.email.cta_id = eml_in.cta_id.strip()
                if eml_in.signature_id is not None and eml_in.signature_id.strip():
                    project.email.signature_id = eml_in.signature_id.strip()
                project.email.edited_by_user = True
            else:
                new_email = EmailDraft(
                    id=str(uuid.uuid4()),
                    project_id=project_id,
                    subject=eml_in.subject or "",
                    greeting=eml_in.greeting or "",
                    body=eml_in.body or "",
                    cta_id=(
                        eml_in.cta_id.strip()
                        if eml_in.cta_id and eml_in.cta_id.strip()
                        else "cta_book_meeting"
                    ),
                    signature_id=(
                        eml_in.signature_id.strip()
                        if eml_in.signature_id and eml_in.signature_id.strip()
                        else "sig_default"
                    ),
                    edited_by_user=True,
                )
                session.add(new_email)

        # Report filename if sent
        if draft_data.report_file_name:
            if project.report:
                project.report.file_name = draft_data.report_file_name
            else:
                raw_ext = (
                    draft_data.report_file_name.split(".")[-1].lower()
                    if "." in draft_data.report_file_name
                    else "docx"
                )
                file_type = raw_ext[:16] if raw_ext in ["pdf", "docx", "doc", "txt"] else "pdf"
                new_report = Report(
                    id=str(uuid.uuid4()),
                    project_id=project_id,
                    file_name=draft_data.report_file_name,
                    file_type=file_type,
                    size_bytes=35000,
                    status="parsed",
                )
                session.add(new_report)

        # Always update updated_at timestamp to now
        project.updated_at = utc_now()

        await session.commit()
        stmt = select(Project).where(Project.id == project_id)
        return (await session.execute(stmt)).scalar_one()
