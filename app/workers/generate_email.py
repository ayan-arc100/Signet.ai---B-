import asyncio
import uuid
from typing import Any

from app.ai import get_text_provider
from app.database import async_session_factory
from app.models.analysis import Analysis
from app.models.email_draft import EmailDraft
from app.models.preset import Preset
from app.models.project import Project
from app.models.recipient import Recipient
from app.models.script import Script
from app.models.video import VideoAsset
from app.workers.base import BaseWorker


async def _run_generate_email(job_id: str, project_id: str) -> None:
    worker = BaseWorker()
    try:
        await worker.update_progress(job_id, 15, "Loading context")

        project_context: dict[str, Any] = {}
        workspace_id = "00000000-0000-0000-0000-000000000001"
        cta_id = "preset-cta-default"
        signature_id = "preset-sig-default"

        async with async_session_factory() as session:
            from sqlalchemy import select

            # Project
            proj_res = await session.execute(select(Project).where(Project.id == project_id))
            project = proj_res.scalar_one_or_none()
            if project:
                workspace_id = project.workspace_id

            # Recipient
            rec_res = await session.execute(select(Recipient).where(Recipient.project_id == project_id))
            recipient = rec_res.scalar_one_or_none()
            if recipient:
                project_context["recipient"] = {
                    "name": recipient.name,
                    "role": recipient.role,
                    "company": recipient.company,
                    "email": recipient.email,
                    "industry": recipient.industry,
                    "business_priorities": recipient.business_priorities,
                }

            # Analysis
            ana_res = await session.execute(select(Analysis).where(Analysis.project_id == project_id))
            analysis = ana_res.scalar_one_or_none()
            if analysis:
                project_context["executive_summary"] = analysis.executive_summary

            # Script
            scr_res = await session.execute(select(Script).where(Script.project_id == project_id))
            script = scr_res.scalar_one_or_none()
            if script:
                project_context["script"] = script.body

            # Video
            vid_res = await session.execute(select(VideoAsset).where(VideoAsset.project_id == project_id))
            video = vid_res.scalar_one_or_none()
            if video:
                project_context["poster_url"] = video.poster_url

            # Default CTA preset
            cta_res = await session.execute(
                select(Preset).where(
                    Preset.workspace_id == workspace_id,
                    Preset.kind == "cta",
                    Preset.is_default.is_(True),
                )
            )
            cta_preset = cta_res.scalar_one_or_none()
            if cta_preset:
                cta_id = cta_preset.id

            # Default Signature preset
            sig_res = await session.execute(
                select(Preset).where(
                    Preset.workspace_id == workspace_id,
                    Preset.kind == "signature",
                    Preset.is_default.is_(True),
                )
            )
            sig_preset = sig_res.scalar_one_or_none()
            if sig_preset:
                signature_id = sig_preset.id

        await worker.update_progress(job_id, 50, "Drafting subject and body")

        ai_provider = get_text_provider()
        email_result = await ai_provider.generate_email(project_context)

        await worker.update_progress(job_id, 85, "Applying signature and saving draft")

        async with async_session_factory() as session:
            from sqlalchemy import select

            draft_res = await session.execute(select(EmailDraft).where(EmailDraft.project_id == project_id))
            draft = draft_res.scalar_one_or_none()

            if draft:
                draft.subject = email_result.subject
                draft.greeting = email_result.greeting
                draft.body = email_result.body
                draft.cta_id = cta_id
                draft.signature_id = signature_id
                draft.edited_by_user = False
            else:
                draft = EmailDraft(
                    id=str(uuid.uuid4()),
                    project_id=project_id,
                    subject=email_result.subject,
                    greeting=email_result.greeting,
                    body=email_result.body,
                    cta_id=cta_id,
                    signature_id=signature_id,
                    edited_by_user=False,
                )
                session.add(draft)

            # Update project status
            proj_stmt = select(Project).where(Project.id == project_id)
            p_res = await session.execute(proj_stmt)
            p = p_res.scalar_one_or_none()
            if p:
                p.status = "ready_for_review"

            await session.commit()
            await session.refresh(draft)

            result_payload = {
                "id": draft.id,
                "projectId": draft.project_id,
                "subject": draft.subject,
                "greeting": draft.greeting,
                "body": draft.body,
                "ctaId": draft.cta_id,
                "signatureId": draft.signature_id,
                "editedByUser": draft.edited_by_user,
            }
            await worker.complete(job_id, result_payload)
    except Exception as e:  # noqa: BLE001
        await worker.fail(job_id, "AI_ERROR", str(e), retryable=True)


def enqueue_generate_email(job_id: str, project_id: str) -> None:
    try:
        loop = asyncio.get_running_loop()
        loop.create_task(_run_generate_email(job_id, project_id))
    except RuntimeError:
        asyncio.run(_run_generate_email(job_id, project_id))

