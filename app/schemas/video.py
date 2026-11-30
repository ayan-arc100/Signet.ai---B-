from typing import Literal

from app.schemas.common import CamelModel

VideoFormat = Literal["landscape", "portrait", "square"]


class VideoOptionsInput(CamelModel):
    avatar_id: str
    voice_id: str
    script_style_id: str | None = None
    format: VideoFormat = "landscape"
    resolution: Literal["1080p", "720p"] = "720p"
    captions: bool = True
    branding_id: str | None = None
    script_text: str | None = None
    prompt: str | None = None
    background_prompt: str | None = None


class VideoAssetSchema(CamelModel):
    id: str
    project_id: str
    job_id: str
    avatar_id: str
    voice_id: str
    format: VideoFormat
    captions: bool
    branding_id: str | None = None
    playback_url: str | None = None
    poster_url: str | None = None
    duration_sec: int | None = None
