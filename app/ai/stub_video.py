from pathlib import Path
from typing import Any, Literal

from app.ai.base import VideoProvider, VideoRenderResult


class StubVideoProvider(VideoProvider):
    """Stub video provider producing valid 10-second MP4 video and poster frames."""

    async def render(
        self,
        script_text: str,
        avatar_config: dict[str, Any],
        voice_config: dict[str, Any],
        format: Literal["landscape", "portrait", "square"] = "landscape",
        captions: bool = True,
        resolution: Literal["1080p", "720p"] = "720p",
        background_prompt: str | None = None,
        **kwargs: Any,
    ) -> VideoRenderResult:
        first_line = script_text.split(".")[0] if script_text else "Personalized Video Briefing"
        avatar_name = avatar_config.get("name", "Avatar")

        # Load valid 10-second MP4 file
        assets_dir = Path(__file__).resolve().parent.parent.parent / "assets"
        sample_mp4 = assets_dir / "sample_briefing_10s.mp4"

        if sample_mp4.is_file():
            video_payload = sample_mp4.read_bytes()
        else:
            video_payload = (
                f"SIGNET_MOCK_VIDEO::{avatar_name}::{format}::{captions}::{first_line}".encode()
            )

        # SVG poster frame
        poster_svg = f"""<svg xmlns="http://www.w3.org/2000/svg" width="640" height="360" viewBox="0 0 640 360">
  <rect width="640" height="360" fill="#18181b"/>
  <circle cx="320" cy="160" r="48" fill="#3f3f46"/>
  <polygon points="312,140 336,160 312,180" fill="#f4f4f5"/>
  <text x="320" y="240" fill="#f4f4f5" font-family="sans-serif" font-size="16" text-anchor="middle">{avatar_name} - {first_line[:40]}...</text>
</svg>"""

        return VideoRenderResult(
            video_bytes=video_payload,
            poster_bytes=poster_svg.encode("utf-8"),
            duration_sec=10,
        )

