from typing import Annotated

from fastapi import APIRouter, Depends, File, Query, UploadFile, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.dependencies import get_current_workspace_id, get_db
from app.exceptions import ApiError
from app.schemas.analysis import AnalysisSchema
from app.schemas.common import CamelModel
from app.schemas.email_draft import EmailDraftSchema
from app.schemas.job import JobSchema
from app.schemas.package import PackageSchema
from app.schemas.project import (
    CreateProjectInput,
    DashboardStatsSchema,
    ProjectSchema,
    ProjectStatus,
    SaveDraftInput,
)
from app.schemas.recipient import RecipientInput
from app.schemas.report import ReportSchema
from app.schemas.script import ScriptSchema
from app.schemas.video import VideoAssetSchema, VideoOptionsInput
from app.services.analysis_service import AnalysisService
from app.services.email_service import EmailService
from app.services.package_service import PackageService
from app.services.project_service import ProjectService
from app.services.report_service import ReportService
from app.services.script_service import ScriptService
from app.services.video_service import VideoService

router = APIRouter(tags=["projects"])
analysis_service = AnalysisService()
email_service = EmailService()
package_service = PackageService()
report_service = ReportService()
script_service = ScriptService()
video_service = VideoService()


@router.get("/projects", response_model=list[ProjectSchema])
async def list_projects(
    session: Annotated[AsyncSession, Depends(get_db)],
    workspace_id: Annotated[str, Depends(get_current_workspace_id)],
    status: Annotated[ProjectStatus | None, Query(description="Filter by project status")] = None,
    query: Annotated[str | None, Query(description="Search project name")] = None,
) -> list[ProjectSchema]:
    projects = await ProjectService.list_projects(
        session=session,
        workspace_id=workspace_id,
        status=status,
        query=query,
    )
    return [ProjectSchema.model_validate(p) for p in projects]


@router.post("/projects", response_model=ProjectSchema, status_code=status.HTTP_201_CREATED)
async def create_project(
    session: Annotated[AsyncSession, Depends(get_db)],
    workspace_id: Annotated[str, Depends(get_current_workspace_id)],
    input_data: CreateProjectInput | None = None,
) -> ProjectSchema:
    name = input_data.name if input_data else None
    project = await ProjectService.create_project(
        session=session,
        workspace_id=workspace_id,
        name=name,
    )
    return ProjectSchema.model_validate(project)


@router.get("/projects/{id}", response_model=ProjectSchema)
async def get_project(
    id: str,
    session: Annotated[AsyncSession, Depends(get_db)],
    workspace_id: Annotated[str, Depends(get_current_workspace_id)],
) -> ProjectSchema:
    project = await ProjectService.get_project(
        session=session,
        workspace_id=workspace_id,
        project_id=id,
    )
    return ProjectSchema.model_validate(project)


@router.delete("/projects/{id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_project(
    id: str,
    session: Annotated[AsyncSession, Depends(get_db)],
    workspace_id: Annotated[str, Depends(get_current_workspace_id)],
) -> None:
    await ProjectService.delete_project(
        session=session,
        workspace_id=workspace_id,
        project_id=id,
    )


@router.post("/projects/{id}/duplicate", response_model=ProjectSchema, status_code=status.HTTP_201_CREATED)
async def duplicate_project(
    id: str,
    session: Annotated[AsyncSession, Depends(get_db)],
    workspace_id: Annotated[str, Depends(get_current_workspace_id)],
) -> ProjectSchema:
    new_project = await ProjectService.duplicate_project(
        session=session,
        workspace_id=workspace_id,
        project_id=id,
    )
    return ProjectSchema.model_validate(new_project)


@router.put("/projects/{id}/draft", response_model=ProjectSchema)
async def save_draft(
    id: str,
    input_data: SaveDraftInput,
    session: Annotated[AsyncSession, Depends(get_db)],
    workspace_id: Annotated[str, Depends(get_current_workspace_id)],
) -> ProjectSchema:
    project = await ProjectService.save_draft(
        session=session,
        workspace_id=workspace_id,
        project_id=id,
        draft_data=input_data,
    )
    return ProjectSchema.model_validate(project)


@router.post("/projects/{id}/report", response_model=JobSchema[ReportSchema])
async def upload_report(
    id: str,
    file: Annotated[UploadFile, File(...)],
    session: Annotated[AsyncSession, Depends(get_db)],
    workspace_id: Annotated[str, Depends(get_current_workspace_id)],
) -> JobSchema[ReportSchema]:
    return await report_service.upload_report(
        db=session,
        project_id=id,
        workspace_id=workspace_id,
        file=file,
    )


@router.post("/projects/{id}/analyze", response_model=JobSchema[AnalysisSchema])
async def analyze_report(
    id: str,
    recipient: RecipientInput,
    session: Annotated[AsyncSession, Depends(get_db)],
    workspace_id: Annotated[str, Depends(get_current_workspace_id)],
) -> JobSchema[AnalysisSchema]:
    return await analysis_service.analyze_report(
        db=session,
        project_id=id,
        workspace_id=workspace_id,
        recipient=recipient,
    )


@router.post("/projects/{id}/script", response_model=JobSchema[ScriptSchema])
async def generate_script(
    id: str,
    session: Annotated[AsyncSession, Depends(get_db)],
    workspace_id: Annotated[str, Depends(get_current_workspace_id)],
    analysis: AnalysisSchema | None = None,
    style_id: Annotated[str | None, Query(description="Preset style ID for the script")] = None,
) -> JobSchema[ScriptSchema]:
    return await script_service.generate_script(
        db=session,
        project_id=id,
        workspace_id=workspace_id,
        analysis_input=analysis,
        style_id=style_id,
    )


class UpdateScriptInput(CamelModel):
    body: str


@router.put("/projects/{id}/script", response_model=ScriptSchema)
async def update_script(
    id: str,
    input_data: UpdateScriptInput,
    session: Annotated[AsyncSession, Depends(get_db)],
    workspace_id: Annotated[str, Depends(get_current_workspace_id)],
) -> ScriptSchema:
    from app.models.script import Script
    from sqlalchemy import select
    import uuid

    stmt = select(Script).where(Script.project_id == id)
    res = await session.execute(stmt)
    script = res.scalar_one_or_none()
    words = len(input_data.body.split())
    dur = max(15, int(words / 2.5))
    if not script:
        script = Script(
            id=str(uuid.uuid4()),
            project_id=id,
            body=input_data.body,
            estimated_duration_sec=dur,
            style_id="default",
            edited_by_user=True,
        )
        session.add(script)
    else:
        script.body = input_data.body
        script.estimated_duration_sec = dur
        script.edited_by_user = True
    await session.commit()
    await session.refresh(script)
    return ScriptSchema.model_validate(script)


class ReportScriptGenResponse(CamelModel):
    subject: str
    insights: list[str]
    script: str


@router.post(
    "/projects/{id}/generate-script-from-report",
    response_model=ReportScriptGenResponse,
)
async def generate_script_from_report(
    id: str,
    session: Annotated[AsyncSession, Depends(get_db)],
    workspace_id: Annotated[str, Depends(get_current_workspace_id)],
    presenter_name: Annotated[
        str | None, Query(description="Presenter / Account user name")
    ] = None,
) -> ReportScriptGenResponse:
    project = await ProjectService.get_project(
        session=session,
        workspace_id=workspace_id,
        project_id=id,
    )
    if not project or not project.report:
        raise ApiError("NOT_FOUND", "Project has no uploaded report to scan", status=404)

    effective_presenter = (presenter_name or "").strip()
    if not effective_presenter:
        from sqlalchemy import select
        from app.models.preset import Preset

        stmt = select(Preset).where(
            Preset.workspace_id == workspace_id, Preset.kind == "avatar"
        )
        res = await session.execute(stmt)
        for p in res.scalars().all():
            if "priyabrata" in p.name.lower():
                effective_presenter = "Priyabrata Goze"
                break
        if not effective_presenter:
            effective_presenter = "Priyabrata Goze"

    report_text = project.report.excerpt or ""
    # If excerpt is short or empty, try reading directly from storage/file
    if len(report_text) < 100 and project.report.storage_url:
        from pathlib import Path
        from app.config import settings

        raw_path = project.report.storage_url.lstrip("/\\")
        if raw_path.startswith("uploads/") or raw_path.startswith("uploads\\"):
            raw_path = raw_path[8:]
        candidates = [
            Path(settings.STORAGE_PATH) / raw_path,
            Path("uploads") / raw_path,
            Path("server/uploads") / raw_path,
            Path(r"C:\Users\gozep\OneDrive\Desktop\signet.ai\server\uploads") / raw_path,
        ]
        for c in candidates:
            if c.is_file():
                try:
                    if c.suffix.lower() == ".pdf":
                        import pypdf

                        reader = pypdf.PdfReader(str(c))
                        report_text = "\n\n".join(
                            [p.extract_text() or "" for p in reader.pages]
                        ).strip()
                    elif c.suffix.lower() == ".docx":
                        import docx

                        doc = docx.Document(str(c))
                        report_text = "\n\n".join(
                            [p.text for p in doc.paragraphs if p.text.strip()]
                        ).strip()
                except Exception:
                    pass
                break

    if not report_text:
        report_text = f"Report document {project.report.file_name}"

    from app.ai import get_text_provider

    provider = get_text_provider()
    gen = await provider.scan_report_and_generate_script(
        report_text,
        file_name=project.report.file_name,
        presenter_name=effective_presenter,
    )

    import uuid
    from sqlalchemy import select
    from app.models.analysis import Analysis
    from app.models.script import Script

    analysis_res = await session.execute(
        select(Analysis).where(Analysis.project_id == id)
    )
    analysis = analysis_res.scalar_one_or_none()
    key_insights = [
        {"id": str(uuid.uuid4()), "title": item, "detail": ""}
        for item in gen.get("insights", [])
    ]
    talking_points = [
        {"id": str(uuid.uuid4()), "order": idx + 1, "text": item, "included": True}
        for idx, item in enumerate(gen.get("insights", []))
    ]
    if analysis:
        analysis.executive_summary = gen["subject"]
        analysis.key_insights = key_insights
        analysis.talking_points = talking_points
    else:
        analysis = Analysis(
            id=str(uuid.uuid4()),
            project_id=id,
            executive_summary=gen["subject"],
            key_insights=key_insights,
            talking_points=talking_points,
        )
        session.add(analysis)

    script_res = await session.execute(
        select(Script).where(Script.project_id == id)
    )
    script_obj = script_res.scalar_one_or_none()
    words = len(gen["script"].split())
    dur = max(15, int(words / 2.5))
    if script_obj:
        script_obj.body = gen["script"]
        script_obj.estimated_duration_sec = dur
    else:
        script_obj = Script(
            id=str(uuid.uuid4()),
            project_id=id,
            body=gen["script"],
            estimated_duration_sec=dur,
            style_id="default",
        )
        session.add(script_obj)

    await session.commit()

    return ReportScriptGenResponse(
        subject=gen["subject"],
        insights=gen["insights"],
        script=gen["script"],
    )


@router.post("/projects/{id}/video", response_model=JobSchema[VideoAssetSchema])
async def generate_video(
    id: str,
    opts: VideoOptionsInput,
    session: Annotated[AsyncSession, Depends(get_db)],
    workspace_id: Annotated[str, Depends(get_current_workspace_id)],
) -> JobSchema[VideoAssetSchema]:
    return await video_service.generate_video(
        db=session,
        project_id=id,
        workspace_id=workspace_id,
        opts=opts,
    )


@router.post("/projects/{id}/email", response_model=JobSchema[EmailDraftSchema])
async def generate_email(
    id: str,
    session: Annotated[AsyncSession, Depends(get_db)],
    workspace_id: Annotated[str, Depends(get_current_workspace_id)],
) -> JobSchema[EmailDraftSchema]:
    return await email_service.generate_email(
        db=session,
        project_id=id,
        workspace_id=workspace_id,
    )


class EmailGenRequest(CamelModel):
    recipient_name: str | None = None
    recipient_role: str | None = None
    recipient_company: str | None = None
    recipient_email: str | None = None
    recipient_industry: str | None = None
    business_priorities: list[str] | None = None
    notes: str | None = None
    target: str | None = "all"



class EmailGenResponse(CamelModel):
    subject: str
    greeting: str
    body: str
    cta_id: str | None = None
    signature_id: str | None = None
    video_playback_url: str | None = None
    video_poster_url: str | None = None
    video_format: str | None = None


@router.post(
    "/projects/{id}/generate-email-from-recipient",
    response_model=EmailGenResponse,
)
async def generate_email_from_recipient(
    id: str,
    payload: EmailGenRequest,
    session: Annotated[AsyncSession, Depends(get_db)],
    workspace_id: Annotated[str, Depends(get_current_workspace_id)],
) -> EmailGenResponse:
    import uuid
    from sqlalchemy import select
    from app.models.recipient import Recipient
    from app.models.email_draft import EmailDraft
    from app.models.video import VideoAsset
    from app.models.preset import Preset

    project = await ProjectService.get_project(
        session=session,
        workspace_id=workspace_id,
        project_id=id,
    )
    if not project:
        raise ApiError("NOT_FOUND", "Project not found", status=404)

    # 1. Upsert / update Recipient if details provided
    rec_res = await session.execute(select(Recipient).where(Recipient.project_id == id))
    recipient = rec_res.scalar_one_or_none()

    rec_name = (payload.recipient_name or (recipient.name if recipient else "") or "Valued Client").strip()
    rec_role = (payload.recipient_role or (recipient.role if recipient else "") or "Executive").strip()
    rec_company = (payload.recipient_company or (recipient.company if recipient else "") or "Partner").strip()
    rec_email = (payload.recipient_email or (recipient.email if recipient else "") or "").strip()
    rec_industry = payload.recipient_industry or (recipient.industry if recipient else None)
    priorities = (
        payload.business_priorities
        if payload.business_priorities is not None
        else ((recipient.business_priorities if recipient else None) or ["Growth", "AI Automation"])
    )
    user_notes = (payload.notes or "").strip()

    if recipient:
        recipient.name = rec_name
        recipient.role = rec_role
        recipient.company = rec_company
        if rec_email:
            recipient.email = rec_email
        recipient.industry = rec_industry
        recipient.business_priorities = priorities
    else:
        recipient = Recipient(
            id=str(uuid.uuid4()),
            workspace_id=workspace_id,
            project_id=id,
            name=rec_name,
            role=rec_role,
            company=rec_company,
            email=rec_email,
            industry=rec_industry,
            business_priorities=priorities,
            personalisation="medium",
        )
        session.add(recipient)


    await session.commit()
    await session.refresh(recipient)

    # 2. Extract context
    exec_summary = ""
    if project.analysis and project.analysis.executive_summary:
        exec_summary = project.analysis.executive_summary
    elif project.report and project.report.excerpt:
        exec_summary = project.report.excerpt[:500]

    script_text = project.script.body if project.script else ""

    # 3. Call Gemini text provider
    from app.ai import get_text_provider

    provider = get_text_provider()
    project_context = {
        "recipient": {
            "name": rec_name,
            "role": rec_role,
            "company": rec_company,
            "industry": rec_industry,
            "business_priorities": priorities,
        },
        "executive_summary": exec_summary,
        "script": script_text,
        "notes": user_notes,
        "target": payload.target or "all",
    }

    result = await provider.generate_email(project_context)

    # 4. Resolve default CTA and signature
    cta_stmt = select(Preset).where(
        Preset.workspace_id == workspace_id, Preset.kind == "cta", Preset.is_default.is_(True)
    )
    cta_preset = (await session.execute(cta_stmt)).scalar_one_or_none()
    cta_id = cta_preset.id if cta_preset else "cta_book_meeting"

    sig_stmt = select(Preset).where(
        Preset.workspace_id == workspace_id, Preset.kind == "signature", Preset.is_default.is_(True)
    )
    sig_preset = (await session.execute(sig_stmt)).scalar_one_or_none()
    sig_id = sig_preset.id if sig_preset else "sig_default"

    # 5. Persist EmailDraft
    eml_res = await session.execute(select(EmailDraft).where(EmailDraft.project_id == id))
    draft = eml_res.scalar_one_or_none()

    target = payload.target or "all"
    if draft:
        if target in ("all", "subject") and result.subject:
            draft.subject = result.subject
        if target in ("all", "greeting") and result.greeting:
            draft.greeting = result.greeting
        if target in ("all", "body") and result.body:
            draft.body = result.body
        if cta_id and not draft.cta_id:
            draft.cta_id = cta_id
        if sig_id and not draft.signature_id:
            draft.signature_id = sig_id
        draft.edited_by_user = False
    else:
        draft = EmailDraft(
            id=str(uuid.uuid4()),
            project_id=id,
            subject=result.subject or "Executive Summary & Strategic Briefing",
            greeting=result.greeting or f"Hi {rec_name.split()[0] or 'there'},",
            body=result.body or "",
            cta_id=cta_id,
            signature_id=sig_id,
            edited_by_user=False,
        )
        session.add(draft)

    project.status = "ready_for_review"
    await session.commit()
    await session.refresh(draft)

    # 6. Get video playback and poster url
    vid_res = await session.execute(select(VideoAsset).where(VideoAsset.project_id == id))
    video = vid_res.scalar_one_or_none()

    return EmailGenResponse(
        subject=draft.subject,
        greeting=draft.greeting,
        body=draft.body,
        cta_id=draft.cta_id,
        signature_id=draft.signature_id,
        video_playback_url=video.playback_url if video else None,
        video_poster_url=video.poster_url if video else None,
        video_format=video.format if video else "portrait",
    )


@router.post("/projects/{id}/package", response_model=PackageSchema)
async def build_package(
    id: str,
    session: Annotated[AsyncSession, Depends(get_db)],
    workspace_id: Annotated[str, Depends(get_current_workspace_id)],
) -> PackageSchema:
    return await package_service.build_package(
        db=session,
        project_id=id,
        workspace_id=workspace_id,
    )


@router.post("/projects/{id}/mark-sent", response_model=ProjectSchema)
async def mark_project_sent(
    id: str,
    session: Annotated[AsyncSession, Depends(get_db)],
    workspace_id: Annotated[str, Depends(get_current_workspace_id)],
) -> ProjectSchema:
    from datetime import UTC, datetime
    from sqlalchemy import select
    from app.models.package import Package

    project = await ProjectService.get_project(
        session=session,
        workspace_id=workspace_id,
        project_id=id,
    )
    if not project:
        raise ApiError("NOT_FOUND", f"Project '{id}' not found", status=404)

    now = datetime.now(UTC)
    project.status = "sent"

    pkg_stmt = select(Package).where(Package.project_id == id)
    pkg_res = await session.execute(pkg_stmt)
    pkg = pkg_res.scalar_one_or_none()
    if pkg:
        pkg.status = "sent"
        pkg.sent_at = now

    await session.commit()
    await session.refresh(project)
    return ProjectSchema.model_validate(project)


@router.get("/stats", response_model=DashboardStatsSchema)
async def get_stats(
    session: Annotated[AsyncSession, Depends(get_db)],
    workspace_id: Annotated[str, Depends(get_current_workspace_id)],
) -> DashboardStatsSchema:
    stats = await ProjectService.get_stats(
        session=session,
        workspace_id=workspace_id,
    )
    return DashboardStatsSchema.model_validate(stats)
