import asyncio
import uuid
from datetime import UTC, datetime

from app.ai import get_text_provider
from app.database import async_session_factory
from app.models.analysis import Analysis
from app.models.project import Project
from app.models.recipient import Recipient
from app.models.report import Report
from app.schemas.recipient import RecipientSchema
from app.workers.base import BaseWorker


async def _run_analyze_report(
    job_id: str,
    project_id: str,
    recipient_data: dict[str, str | list[str] | None],
) -> None:
    worker = BaseWorker()
    try:
        await worker.update_progress(job_id, 10, "Reading report context")

        report_text = ""
        async with async_session_factory() as session:
            from sqlalchemy import select

            res = await session.execute(select(Report).where(Report.project_id == project_id))
            report = res.scalar_one_or_none()
            if report and report.excerpt:
                report_text = report.excerpt
            else:
                report_text = f"Report document for project {project_id}."

        await worker.update_progress(job_id, 40, "Identifying key insights")

        if not recipient_data.get("id"):
            recipient_data["id"] = str(uuid.uuid4())
        recipient_schema = RecipientSchema.model_validate(recipient_data)
        ai_provider = get_text_provider()
        analysis_result = await ai_provider.analyze_report(report_text, recipient_schema)

        await worker.update_progress(job_id, 75, "Generating talking points")

        # Persist Analysis and attach Recipient to Project
        async with async_session_factory() as session:
            from sqlalchemy import select

            proj_res = await session.execute(select(Project).where(Project.id == project_id))
            project = proj_res.scalar_one_or_none()
            if project:
                project.status = "draft"  # Return back to draft after analysis

            # Upsert Recipient on project
            rec_res = await session.execute(select(Recipient).where(Recipient.project_id == project_id))
            recipient = rec_res.scalar_one_or_none()
            if recipient:
                recipient.name = recipient_schema.name
                recipient.role = recipient_schema.role
                recipient.company = recipient_schema.company
                recipient.email = recipient_schema.email
                recipient.industry = recipient_schema.industry
                recipient.business_priorities = recipient_schema.business_priorities
                recipient.personalisation = recipient_schema.personalisation
            else:
                recipient = Recipient(
                    id=str(uuid.uuid4()),
                    workspace_id=project.workspace_id if project else "00000000-0000-0000-0000-000000000001",
                    project_id=project_id,
                    name=recipient_schema.name,
                    role=recipient_schema.role,
                    company=recipient_schema.company,
                    email=recipient_schema.email,
                    industry=recipient_schema.industry,
                    business_priorities=recipient_schema.business_priorities,
                    personalisation=recipient_schema.personalisation,
                )
                session.add(recipient)

            # Upsert Analysis on project
            ana_res = await session.execute(select(Analysis).where(Analysis.project_id == project_id))
            analysis = ana_res.scalar_one_or_none()
            if analysis:
                analysis.executive_summary = analysis_result.executive_summary
                analysis.key_insights = analysis_result.key_insights
                analysis.talking_points = analysis_result.talking_points
                analysis.generated_at = datetime.now(UTC)
                analysis.edited_by_user = False
            else:
                analysis = Analysis(
                    id=str(uuid.uuid4()),
                    project_id=project_id,
                    executive_summary=analysis_result.executive_summary,
                    key_insights=analysis_result.key_insights,
                    talking_points=analysis_result.talking_points,
                    generated_at=datetime.now(UTC),
                    edited_by_user=False,
                )
                session.add(analysis)

            await session.commit()
            await session.refresh(analysis)

            result_payload = {
                "id": analysis.id,
                "projectId": analysis.project_id,
                "executiveSummary": analysis.executive_summary,
                "keyInsights": analysis.key_insights,
                "talkingPoints": analysis.talking_points,
                "generatedAt": analysis.generated_at.isoformat(),
                "editedByUser": analysis.edited_by_user,
            }
            await worker.complete(job_id, result_payload)
    except Exception as e:  # noqa: BLE001
        await worker.fail(job_id, "AI_ERROR", str(e), retryable=True)


def enqueue_analyze_report(
    job_id: str,
    project_id: str,
    recipient_data: dict[str, str | list[str] | None],
) -> None:
    try:
        loop = asyncio.get_running_loop()
        loop.create_task(_run_analyze_report(job_id, project_id, recipient_data))
    except RuntimeError:
        asyncio.run(_run_analyze_report(job_id, project_id, recipient_data))

