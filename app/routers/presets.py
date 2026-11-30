import logging
import os
from pathlib import Path
from typing import Annotated

import httpx
from fastapi import APIRouter, Body, Depends, Form, Query, Request, UploadFile, status
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession

from app.schemas.common import CamelModel
from app.ai.ling_avatar import (
    analyze_avatar_image,
    generate_avatar_from_prompt,
    generate_avatar_image,
)
from app.dependencies import get_current_workspace_id, get_db
from app.models.base import generate_uuid
from app.schemas.preset import CreatePresetInput, PresetInput, PresetKind, PresetSchema
from app.services.preset_service import PresetService
from app.storage import get_storage

logger = logging.getLogger(__name__)

router = APIRouter(tags=["presets"])


class GenerateAvatarInput(BaseModel):
    prompt: str


class ResynthesizeVoiceInput(CamelModel):
    project_id: str | None = None
    script_text: str | None = None


@router.get("/presets", response_model=list[PresetSchema])
async def list_presets(
    session: Annotated[AsyncSession, Depends(get_db)],
    workspace_id: Annotated[str, Depends(get_current_workspace_id)],
    kind: Annotated[PresetKind | None, Query(description="Filter by preset kind")] = None,
    include_archived: Annotated[bool, Query(description="Include archived presets")] = False,
) -> list[PresetSchema]:
    presets = await PresetService.list_presets(
        session=session,
        workspace_id=workspace_id,
        kind=kind,
        include_archived=include_archived,
    )
    return [PresetSchema.model_validate(p) for p in presets]


@router.post("/presets", response_model=PresetSchema, status_code=status.HTTP_201_CREATED)
async def create_preset(
    input_data: CreatePresetInput,
    session: Annotated[AsyncSession, Depends(get_db)],
    workspace_id: Annotated[str, Depends(get_current_workspace_id)],
) -> PresetSchema:
    preset = await PresetService.create_preset(
        session=session,
        workspace_id=workspace_id,
        input_data=input_data,
    )
    return PresetSchema.model_validate(preset)


@router.post(
    "/presets/avatar/upload",
    response_model=PresetSchema,
    status_code=status.HTTP_201_CREATED,
)
async def upload_avatar_preset(
    file: UploadFile,
    session: Annotated[AsyncSession, Depends(get_db)],
    workspace_id: Annotated[str, Depends(get_current_workspace_id)],
) -> PresetSchema:
    storage = get_storage()
    content = await file.read()
    ext = os.path.splitext(file.filename or "avatar.jpg")[1].lower() or ".jpg"
    raw_key = f"avatars/raw_{generate_uuid()}{ext}"
    content_type = file.content_type or "image/jpeg"
    raw_file_url = await storage.upload(raw_key, content, content_type)

    # 1. Analyze portrait with inclusionai/ling-3.2-flash:free (scans photo features)
    logger.info("Scanning avatar photo features with OpenRouter Ling / Gemini...")
    analysis = await analyze_avatar_image(content, file.filename or "avatar.jpg")
    logger.info("Avatar scan result: %s", analysis)

    # 2. Generate actual photorealistic AI presenter avatar based on scanned features
    prompt_for_gen = f"{analysis.get('name', 'Professional executive')}, {analysis.get('description', 'sharp business suit, confident presentation host')}"
    logger.info("Generating photorealistic AI avatar with prompt: %s", prompt_for_gen)
    img_bytes, mime_type = await generate_avatar_image(prompt_for_gen)

    avatar_display_url = raw_file_url
    if img_bytes:
        ext = ".jpg" if "jpeg" in mime_type else ".webp" if "webp" in mime_type else ".png"
        gen_key = f"avatars/ai_{generate_uuid()}{ext}"
        avatar_display_url = await storage.upload(gen_key, img_bytes, mime_type or "image/jpeg")
        for base in [Path("public"), Path(__file__).resolve().parents[3] / "public"]:
            try:
                pub_path = base / avatar_display_url.lstrip("/\\")
                pub_path.parent.mkdir(parents=True, exist_ok=True)
                pub_path.write_bytes(img_bytes)
            except Exception:
                pass
        logger.info("Avatar image saved successfully at %s", avatar_display_url)

    preset_input = CreatePresetInput(
        kind="avatar",
        name=analysis.get("name", "Custom Avatar"),
        description=analysis.get("description", "AI video presenter avatar."),
        thumbnail_url=avatar_display_url,
        config={
            "image_url": avatar_display_url,
            "thumbnail_url": avatar_display_url,
            "original_photo_url": raw_file_url,
            "filename": file.filename,
            "ai_model": analysis.get("model", "inclusionai/ling-3.2-flash:free"),
        },
    )
    preset = await PresetService.create_preset(
        session=session,
        workspace_id=workspace_id,
        input_data=preset_input,
    )
    return PresetSchema.model_validate(preset)


@router.post(
    "/presets/voice/upload",
    response_model=PresetSchema,
    status_code=status.HTTP_201_CREATED,
)
async def upload_voice_preset(
    request: Request,
    file: UploadFile,
    session: Annotated[AsyncSession, Depends(get_db)],
    workspace_id: Annotated[str, Depends(get_current_workspace_id)],
    name: Annotated[str | None, Form()] = None,
    project_id: Annotated[str | None, Form()] = None,
    script_text: Annotated[str | None, Form()] = None,
) -> PresetSchema:
    from app.ai.voice_cloner import analyze_voice_sample, synthesize_cloned_voice
    from app.models.script import Script
    from sqlalchemy import select

    # Resolve parameters from form or query params
    effective_name = name or request.query_params.get("name")
    effective_project_id = project_id or request.query_params.get("project_id")
    effective_script_text = script_text or request.query_params.get("script_text")

    storage = get_storage()
    content = await file.read()
    ext = os.path.splitext(file.filename or "voice.wav")[1].lower() or ".wav"
    raw_key = f"voices/sample_{generate_uuid()}{ext}"
    content_type = file.content_type or "audio/wav"
    raw_file_url = await storage.upload(raw_key, content, content_type)

    for base in [Path("public"), Path(__file__).resolve().parents[3] / "public"]:
        try:
            pub_path = base / raw_file_url.lstrip("/\\")
            pub_path.parent.mkdir(parents=True, exist_ok=True)
            pub_path.write_bytes(content)
        except Exception:
            pass

    clean_name = (
        effective_name
        or (file.filename or "Voice")
        .rsplit(".", 1)[0]
        .replace("-", " ")
        .replace("_", " ")
        .upper()
    )

    # 1. Analyze voice sample with Google Gemini
    logger.info("Scanning voice sample style with Gemini for '%s'...", clean_name)
    voice_profile = await analyze_voice_sample(content, file.filename or "voice.wav")
    logger.info("Voice profile analyzed: %s", voice_profile)

    # 2. Retrieve the exact script from Report Page
    script_to_read = (effective_script_text or "").strip()
    if not script_to_read and effective_project_id:
        stmt = select(Script).where(Script.project_id == effective_project_id)
        res = await session.execute(stmt)
        proj_script = res.scalar_one_or_none()
        if proj_script and proj_script.body:
            script_to_read = proj_script.body.strip()

    if not script_to_read:
        script_to_read = f"Hello, I am {clean_name}. I am pleased to walk you through our executive briefing and report overview."

    # 3. Synthesize cloned audio reading the exact report script
    cloned_id = generate_uuid()
    cloned_filename = f"cloned_{cloned_id}.mp3"
    cloned_key = f"voices/{cloned_filename}"
    local_output_path = Path("uploads") / "voices" / cloned_filename

    duration_sec, file_size = await synthesize_cloned_voice(
        script_text=script_to_read,
        voice_profile=voice_profile,
        output_path=str(local_output_path),
    )

    cloned_audio_url = raw_file_url
    if local_output_path.exists():
        audio_bytes = local_output_path.read_bytes()
        cloned_audio_url = await storage.upload(cloned_key, audio_bytes, "audio/mpeg")
        for base in [Path("public"), Path(__file__).resolve().parents[3] / "public"]:
            try:
                pub_path = base / cloned_audio_url.lstrip("/\\")
                pub_path.parent.mkdir(parents=True, exist_ok=True)
                pub_path.write_bytes(audio_bytes)
            except Exception:
                pass
        logger.info("Cloned audio saved successfully at %s", cloned_audio_url)

    preset_input = CreatePresetInput(
        kind="voice",
        name=clean_name,
        description=f"Cloned {voice_profile.get('gender', 'male')} voice ({voice_profile.get('accent', 'Indian English')}) reading report script.",
        thumbnail_url=None,
        config={
            "audio_url": cloned_audio_url,
            "sample_audio_url": raw_file_url,
            "filename": file.filename,
            "duration": duration_sec,
            "voice_code": voice_profile.get("voice_code"),
            "gender": voice_profile.get("gender"),
            "accent": voice_profile.get("accent"),
            "tone": voice_profile.get("tone"),
            "script_read": script_to_read,
            "cloned": True,
        },
    )
    preset = await PresetService.create_preset(
        session=session,
        workspace_id=workspace_id,
        input_data=preset_input,
    )
    return PresetSchema.model_validate(preset)


@router.post(
    "/presets/voice/{id}/resynthesize",
    response_model=PresetSchema,
)
async def resynthesize_voice_preset(
    id: str,
    request: Request,
    session: Annotated[AsyncSession, Depends(get_db)],
    workspace_id: Annotated[str, Depends(get_current_workspace_id)],
    input_data: ResynthesizeVoiceInput | None = Body(None),
) -> PresetSchema:
    from app.ai.voice_cloner import synthesize_cloned_voice
    from app.models.script import Script
    from sqlalchemy import select

    preset = await PresetService.get_preset(
        session=session,
        workspace_id=workspace_id,
        preset_id=id,
    )
    if not preset:
        from app.exceptions import NotFoundError
        raise NotFoundError("Preset", id)

    cfg = dict(preset.config or {})
    voice_profile = {
        "voice_code": cfg.get("voice_code", "en-IN-PrabhatNeural"),
        "pitch_adjustment": cfg.get("pitch_adjustment", "+0Hz"),
        "rate_adjustment": cfg.get("rate_adjustment", "+0%"),
    }

    req_script = (input_data.script_text if input_data else None) or request.query_params.get("script_text")
    req_project_id = (input_data.project_id if input_data else None) or request.query_params.get("project_id")

    script_to_read = (req_script or "").strip()
    if not script_to_read and req_project_id:
        stmt = select(Script).where(Script.project_id == req_project_id)
        res = await session.execute(stmt)
        proj_script = res.scalar_one_or_none()
        if proj_script and proj_script.body:
            script_to_read = proj_script.body.strip()

    if not script_to_read:
        script_to_read = cfg.get("script_read") or f"Hello, I am {preset.name}. I am pleased to walk you through our executive briefing."

    cloned_id = generate_uuid()
    cloned_filename = f"cloned_{cloned_id}.mp3"
    cloned_key = f"voices/{cloned_filename}"
    local_output_path = Path("uploads") / "voices" / cloned_filename

    duration_sec, file_size = await synthesize_cloned_voice(
        script_text=script_to_read,
        voice_profile=voice_profile,
        output_path=str(local_output_path),
    )

    storage = get_storage()
    if local_output_path.exists():
        audio_bytes = local_output_path.read_bytes()
        cloned_audio_url = await storage.upload(cloned_key, audio_bytes, "audio/mpeg")
        for base in [Path("public"), Path(__file__).resolve().parents[3] / "public"]:
            try:
                pub_path = base / cloned_audio_url.lstrip("/\\")
                pub_path.parent.mkdir(parents=True, exist_ok=True)
                pub_path.write_bytes(audio_bytes)
            except Exception:
                pass
        cfg["audio_url"] = cloned_audio_url
        cfg["duration"] = duration_sec
        cfg["script_read"] = script_to_read

    preset.config = cfg
    await session.commit()
    await session.refresh(preset)
    return PresetSchema.model_validate(preset)



@router.post(
    "/presets/avatar/generate",
    response_model=PresetSchema,
    status_code=status.HTTP_201_CREATED,
)
async def generate_avatar_preset(
    input_data: GenerateAvatarInput,
    session: Annotated[AsyncSession, Depends(get_db)],
    workspace_id: Annotated[str, Depends(get_current_workspace_id)],
) -> PresetSchema:
    logger.info("Generating avatar preset for prompt: '%s'", input_data.prompt)
    gen_data = await generate_avatar_from_prompt(input_data.prompt)
    logger.info("Avatar persona data: %s", gen_data)
    prompt_for_gen = f"{gen_data.get('name', 'AI Avatar')}, {gen_data.get('description', input_data.prompt)}"
    img_bytes, mime_type = await generate_avatar_image(prompt_for_gen)

    storage = get_storage()
    if not img_bytes:
        from fastapi import HTTPException
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="AI image generator is cooling down (45s rate limit). Please wait 15 seconds and tap Generate again!",
        )

    ext = ".jpg" if "jpeg" in mime_type else ".webp" if "webp" in mime_type else ".png"
    gen_key = f"avatars/ai_{generate_uuid()}{ext}"
    avatar_display_url = await storage.upload(gen_key, img_bytes, mime_type or "image/jpeg")
    for base in [Path("public"), Path(__file__).resolve().parents[3] / "public"]:
        try:
            pub_path = base / avatar_display_url.lstrip("/\\")
            pub_path.parent.mkdir(parents=True, exist_ok=True)
            pub_path.write_bytes(img_bytes)
        except Exception:
            pass
    logger.info("Text-to-Avatar image saved successfully at %s", avatar_display_url)

    preset_input = CreatePresetInput(
        kind="avatar",
        name=gen_data.get("name", "AI Avatar"),
        description=gen_data.get("description", "Generated AI avatar persona."),
        thumbnail_url=avatar_display_url,
        config={
            "image_url": avatar_display_url,
            "thumbnail_url": avatar_display_url,
            "prompt": input_data.prompt,
            "ai_model": gen_data.get("model", "inclusionai/ling-3.2-flash:free"),
        },
    )
    preset = await PresetService.create_preset(
        session=session,
        workspace_id=workspace_id,
        input_data=preset_input,
    )
    return PresetSchema.model_validate(preset)


@router.patch("/presets/{id}", response_model=PresetSchema)
async def update_preset(
    id: str,
    input_data: PresetInput,
    session: Annotated[AsyncSession, Depends(get_db)],
    workspace_id: Annotated[str, Depends(get_current_workspace_id)],
) -> PresetSchema:
    preset = await PresetService.update_preset(
        session=session,
        workspace_id=workspace_id,
        preset_id=id,
        input_data=input_data,
    )
    return PresetSchema.model_validate(preset)


@router.delete("/presets/{id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_preset(
    id: str,
    session: Annotated[AsyncSession, Depends(get_db)],
    workspace_id: Annotated[str, Depends(get_current_workspace_id)],
) -> None:
    await PresetService.delete_preset(
        session=session,
        workspace_id=workspace_id,
        preset_id=id,
    )


@router.post("/presets/{id}/archive", response_model=PresetSchema)
async def archive_preset(
    id: str,
    session: Annotated[AsyncSession, Depends(get_db)],
    workspace_id: Annotated[str, Depends(get_current_workspace_id)],
) -> PresetSchema:
    preset = await PresetService.archive_preset(
        session=session,
        workspace_id=workspace_id,
        preset_id=id,
    )
    return PresetSchema.model_validate(preset)


@router.post("/presets/{id}/restore", response_model=PresetSchema)
async def restore_preset(
    id: str,
    session: Annotated[AsyncSession, Depends(get_db)],
    workspace_id: Annotated[str, Depends(get_current_workspace_id)],
) -> PresetSchema:
    preset = await PresetService.restore_preset(
        session=session,
        workspace_id=workspace_id,
        preset_id=id,
    )
    return PresetSchema.model_validate(preset)


@router.post("/presets/{id}/default", response_model=PresetSchema)
async def set_default_preset(
    id: str,
    session: Annotated[AsyncSession, Depends(get_db)],
    workspace_id: Annotated[str, Depends(get_current_workspace_id)],
) -> PresetSchema:
    preset = await PresetService.set_default_preset(
        session=session,
        workspace_id=workspace_id,
        preset_id=id,
    )
    return PresetSchema.model_validate(preset)
