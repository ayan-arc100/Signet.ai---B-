import asyncio
import uuid
from typing import Any

from app.ai import get_text_provider
from app.database import async_session_factory
from app.models.preset import Preset
from app.models.script import Script
from app.schemas.analysis import AnalysisSchema
from app.workers.base import BaseWorker


async def _run_generate_script(
    job_id: str,
    project_id: str,
    analysis_data: dict[str, Any],
    style_id: str | None = None,
) -> None:
    worker = BaseWorker()
    try:
        await worker.update_progress(job_id, 15, "Loading analysis")

        analysis_schema = AnalysisSchema.model_validate(analysis_data)
        ai_provider = get_text_provider()

        style_config: dict[str, Any] = {}
        chosen_style_id = style_id or "default-script-style"

        # Load style config if style_id exists
        async with async_session_factory() as session:
            from sqlalchemy import select

            if style_id:
                stmt = select(Preset).where(Preset.id == style_id, Preset.kind == "scriptStyle")
                res = await session.execute(stmt)
                preset = res.scalar_one_or_none()
                if preset:
                    style_config = preset.config
            else:
                # Find default script style
                stmt = select(Preset).where(Preset.kind == "scriptStyle", Preset.is_default.is_(True))
                res = await session.execute(stmt)
                default_preset = res.scalar_one_or_none()
                if default_preset:
                    style_config = default_preset.config
                    chosen_style_id = default_preset.id

        await worker.update_progress(job_id, 50, "Applying style and drafting script")
        script_result = await ai_provider.generate_script(analysis_schema, style_config)

        await worker.update_progress(job_id, 85, "Estimating duration")

        # Persist Script record
        async with async_session_factory() as session:
            from sqlalchemy import select

            script_stmt = select(Script).where(Script.project_id == project_id)
            script_res = await session.execute(script_stmt)
            script = script_res.scalar_one_or_none()

            if script:
                script.body = script_result.script_text
                script.estimated_duration_sec = script_result.estimated_duration_sec
                script.style_id = chosen_style_id
                script.edited_by_user = False
            else:
                script = Script(
                    id=str(uuid.uuid4()),
                    project_id=project_id,
                    body=script_result.script_text,
                    estimated_duration_sec=script_result.estimated_duration_sec,
                    style_id=chosen_style_id,
                    edited_by_user=False,
                )
                session.add(script)

            await session.commit()
            await session.refresh(script)

            result_payload = {
                "id": script.id,
                "projectId": script.project_id,
                "body": script.body,
                "estimatedDurationSec": script.estimated_duration_sec,
                "styleId": script.style_id,
                "editedByUser": script.edited_by_user,
            }
            await worker.complete(job_id, result_payload)
    except Exception as e:  # noqa: BLE001
        await worker.fail(job_id, "AI_ERROR", str(e), retryable=True)


def enqueue_generate_script(
    job_id: str,
    project_id: str,
    analysis_data: dict[str, Any],
    style_id: str | None = None,
) -> None:
    try:
        loop = asyncio.get_running_loop()
        loop.create_task(_run_generate_script(job_id, project_id, analysis_data, style_id))
    except RuntimeError:
        asyncio.run(_run_generate_script(job_id, project_id, analysis_data, style_id))

