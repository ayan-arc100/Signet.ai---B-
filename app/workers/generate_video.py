import asyncio
from typing import Any

from app.ai import get_video_provider
from app.database import async_session_factory
from app.models.preset import Preset
from app.models.project import Project
from app.models.script import Script
from app.models.video import VideoAsset
from app.storage import get_storage
from app.workers.base import BaseWorker


async def _run_generate_video(
    job_id: str,
    project_id: str,
    video_asset_id: str,
    opts: dict[str, Any],
) -> None:
    worker = BaseWorker()
    storage = get_storage()
    try:
        await worker.update_progress(job_id, 10, "Preparing script and presets")

        script_text = ""
        avatar_config: dict[str, Any] = {}
        voice_config: dict[str, Any] = {}

        async with async_session_factory() as session:
            from sqlalchemy import select

            # Load Script from opts or DB
            script_res = await session.execute(select(Script).where(Script.project_id == project_id))
            script = script_res.scalar_one_or_none()
            if opts.get("script_text"):
                script_text = opts["script_text"]
                if script:
                    script.body = script_text
                    script.edited_by_user = True
                    await session.commit()
            elif script and script.body:
                script_text = script.body
            else:
                script_text = "Executive briefing and personalized AI insights based on your uploaded report."

            # Load Avatar preset (from Step 1)
            target_avatar_id = opts.get("avatar_id")
            avatar_preset = None
            if target_avatar_id:
                avatar_res = await session.execute(
                    select(Preset).where(Preset.id == target_avatar_id, Preset.kind == "avatar")
                )
                avatar_preset = avatar_res.scalar_one_or_none()

            if not avatar_preset:
                all_avts = (await session.execute(
                    select(Preset).where(Preset.kind == "avatar")
                )).scalars().all()
                custom_avts = [a for a in all_avts if a.id.startswith("ava_")]
                avatar_preset = custom_avts[-1] if custom_avts else (all_avts[0] if all_avts else None)

            if avatar_preset:
                avatar_config = dict(avatar_preset.config or {})
                avatar_config.setdefault("name", avatar_preset.name)
                if avatar_preset.thumbnail_url:
                    avatar_config["thumbnail_url"] = avatar_preset.thumbnail_url
                    if not avatar_config.get("image_url"):
                        avatar_config["image_url"] = avatar_preset.thumbnail_url

            # Load Voice preset (from Step 3)
            target_voice_id = opts.get("voice_id")
            voice_preset = None
            if target_voice_id:
                voice_res = await session.execute(
                    select(Preset).where(Preset.id == target_voice_id, Preset.kind == "voice")
                )
                voice_preset = voice_res.scalar_one_or_none()

            if not voice_preset:
                all_vois = (await session.execute(
                    select(Preset).where(Preset.kind == "voice")
                )).scalars().all()
                cloned_vois = [v for v in all_vois if v.config and v.config.get("cloned")]
                voice_preset = cloned_vois[-1] if cloned_vois else (all_vois[0] if all_vois else None)

            if voice_preset:
                voice_config = dict(voice_preset.config or {})
                voice_config.setdefault("name", voice_preset.name)

        await worker.update_progress(job_id, 35, "Synthesising voice and rendering avatar")

        video_provider = get_video_provider()
        bg_prompt = opts.get("prompt") or opts.get("background_prompt")
        render_result = await video_provider.render(
            script_text=script_text,
            avatar_config=avatar_config,
            voice_config=voice_config,
            format=opts.get("format", "landscape"),
            captions=opts.get("captions", True),
            resolution=opts.get("resolution", "720p"),
            background_prompt=bg_prompt,
        )

        await worker.update_progress(job_id, 70, "Encoding video and generating poster")

        # Save video and poster to storage with version tag to ensure fresh URL
        import time
        v_tag = int(time.time())
        video_key = f"videos/{project_id}/{video_asset_id}_{v_tag}.mp4"
        poster_key = f"posters/{project_id}/{video_asset_id}_{v_tag}.svg"

        playback_url = await storage.upload(video_key, render_result.video_bytes, "video/mp4")
        poster_url = await storage.upload(poster_key, render_result.poster_bytes, "image/svg+xml")

        from pathlib import Path
        for base in [Path("public"), Path(__file__).resolve().parents[3] / "public"]:
            try:
                pub_path = base / playback_url.lstrip("/\\")
                pub_path.parent.mkdir(parents=True, exist_ok=True)
                pub_path.write_bytes(render_result.video_bytes)
            except Exception:
                pass

        await worker.update_progress(job_id, 90, "Finalising video asset")

        async with async_session_factory() as session:
            from sqlalchemy import select

            res = await session.execute(select(VideoAsset).where(VideoAsset.id == video_asset_id))
            asset = res.scalar_one_or_none()
            if asset:
                asset.playback_url = playback_url
                asset.poster_url = poster_url
                asset.duration_sec = render_result.duration_sec
                asset.format = opts.get("format", "landscape")
                if opts.get("avatar_id"):
                    asset.avatar_id = opts["avatar_id"]
                if opts.get("voice_id"):
                    asset.voice_id = opts["voice_id"]

            proj_res = await session.execute(select(Project).where(Project.id == project_id))
            project = proj_res.scalar_one_or_none()
            if project:
                project.status = "draft"  # video pending clears back to draft or ready_for_review

            await session.commit()
            if asset:
                await session.refresh(asset)

            result_payload = {
                "id": asset.id if asset else video_asset_id,
                "projectId": project_id,
                "jobId": job_id,
                "avatarId": opts.get("avatar_id"),
                "voiceId": opts.get("voice_id"),
                "format": opts.get("format", "landscape"),
                "captions": opts.get("captions", True),
                "brandingId": opts.get("branding_id"),
                "playbackUrl": playback_url,
                "posterUrl": poster_url,
                "durationSec": render_result.duration_sec,
            }
            await worker.complete(job_id, result_payload)
    except Exception as e:  # noqa: BLE001
        await worker.fail(job_id, "AI_ERROR", str(e), retryable=True)


def enqueue_generate_video(
    job_id: str,
    project_id: str,
    video_asset_id: str,
    opts: dict[str, Any],
) -> None:
    try:
        loop = asyncio.get_running_loop()
        loop.create_task(_run_generate_video(job_id, project_id, video_asset_id, opts))
    except RuntimeError:
        asyncio.run(_run_generate_video(job_id, project_id, video_asset_id, opts))
