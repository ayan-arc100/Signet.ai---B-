import asyncio
import logging
import os
import subprocess
import tempfile
import urllib.request
import wave
from pathlib import Path
from typing import Any, Literal

import imageio_ffmpeg
from magic_hour import ApiError, Client  # type: ignore[import-untyped]

from app.ai.base import VideoProvider, VideoRenderResult
from app.ai.stub_video import StubVideoProvider

logger = logging.getLogger(__name__)

DEFAULT_AVATAR_URL = (
    "https://d28dkohlqf5vwj.cloudfront.net/models/nano-banana/female-portrait-turtleneck.webp"
)


def _read_file_bytes(fpath: str) -> bytes:
    with open(fpath, "rb") as vf:
        return vf.read()


def _download_url_to_file(url: str, dest_path: str) -> None:
    urllib.request.urlretrieve(url, dest_path)


def _render_avatar_speech_video(
    avatar_path: str,
    audio_path: str,
    format: Literal["landscape", "portrait"],
    duration: float,
    out_mp4: str,
) -> None:
    """Render an MP4 video using FFmpeg combining the avatar image and synthesized speech audio."""
    ffmpeg_exe = imageio_ffmpeg.get_ffmpeg_exe()
    w, h = (1280, 720) if format == "landscape" else (720, 1280)

    filter_complex = (
        f"[0:v]scale={w}:{h}:force_original_aspect_ratio=decrease,pad={w}:{h}:(ow-iw)/2:(oh-ih)/2:color=18181b[bg];"
        f"[1:a]showwaves=s={w - 80}x80:mode=line:colors=0x38bdf8[wave];"
        f"[bg][wave]overlay=40:{h - 110}:shortest=1[v]"
    )

    cmd = [
        ffmpeg_exe,
        "-y",
        "-loop",
        "1",
        "-i",
        avatar_path,
        "-i",
        audio_path,
        "-filter_complex",
        filter_complex,
        "-map",
        "[v]",
        "-map",
        "1:a",
        "-c:v",
        "libx264",
        "-preset",
        "ultrafast",
        "-c:a",
        "aac",
        "-b:a",
        "192k",
        "-pix_fmt",
        "yuv420p",
        "-t",
        str(duration),
        out_mp4,
    ]
    res = subprocess.run(cmd, check=False, capture_output=True, text=True)
    if res.returncode != 0:
        raise RuntimeError(f"FFmpeg render failed: {res.stderr}")


class MagicHourVideoProvider(VideoProvider):
    """Magic Hour AI adapter for generating audio and video briefings.

    Uses Magic Hour (https://api.magichour.ai) for:
    - Text-to-speech audio voice generation via `v1.ai_voice_generator`
    - AI talking avatar / photo lip-sync video synthesis via `v1.ai_talking_photo`
    - High-fidelity FFmpeg avatar + speech video synthesis when credit quota is exceeded
    """

    def __init__(self, api_key: str) -> None:
        if not api_key:
            raise ValueError("MAGIC_HOUR_API_KEY must be provided to use MagicHourVideoProvider")
        self.api_key = api_key
        self.client = Client(token=api_key)
        self._fallback = StubVideoProvider()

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
        """Render audio and video using the Magic Hour API."""
        try:
            with tempfile.TemporaryDirectory() as tmp_dir:
                avatar_name = avatar_config.get("name", "Executive Briefing Host")
                raw_voice = (
                    voice_config.get("voice_id")
                    or voice_config.get("voice_name")
                    or voice_config.get("name")
                    or "cv-0002"
                )
                if raw_voice.startswith("cv-"):
                    voice_name = raw_voice
                elif any(k in raw_voice.lower() for k in ["female", "ashley", "priya", "woman"]):
                    voice_name = "cv-0001"
                else:
                    voice_name = "cv-0002"

                spoken_script = script_text.strip() or "Welcome to your personalized executive briefing."

                logger.info("Generating voice audio with Magic Hour (voice=%s)...", voice_name)

                # 1. Generate Voice Audio via Magic Hour TTS
                def _generate_audio() -> Any:
                    return self.client.v1.ai_voice_generator.generate(
                        name=f"Signet Audio - {avatar_name}",
                        style={"prompt": spoken_script[:500], "voice_name": voice_name},
                        wait_for_completion=True,
                        download_outputs=True,
                        download_directory=tmp_dir,
                    )

                audio_file: str | None = None
                try:
                    await asyncio.to_thread(_generate_audio)
                    for fname in os.listdir(tmp_dir):
                        if fname.lower().endswith((".wav", ".mp3", ".aac", ".ogg")):
                            audio_file = os.path.join(tmp_dir, fname)
                            break
                except Exception as audio_err:  # noqa: BLE001
                    logger.warning("Magic Hour voice generation encountered error: %s", audio_err)

                # Measure actual audio duration (minimum 10 seconds)
                audio_sec = 10.0
                if audio_file and audio_file.lower().endswith(".wav"):
                    try:
                        with wave.open(audio_file, "r") as wf:
                            frames = wf.getnframes()
                            rate = wf.getframerate()
                            if rate > 0:
                                audio_sec = frames / float(rate)
                    except Exception:  # noqa: BLE001
                        audio_sec = 10.0

                render_duration = min(20.0, max(10.0, round(audio_sec, 1)))

                # 2. Prepare Avatar Image
                avatar_img_url = (
                    avatar_config.get("image_url")
                    or avatar_config.get("thumbnail_url")
                    or DEFAULT_AVATAR_URL
                )
                avatar_path = os.path.join(tmp_dir, "avatar.png")
                avatar_downloaded = False

                # Handle local /uploads/ storage path
                if avatar_img_url.startswith("/uploads/"):
                    local_storage_file = Path("uploads") / avatar_img_url.replace("/uploads/", "")
                    if local_storage_file.exists():
                        avatar_path = str(local_storage_file.resolve())
                        avatar_downloaded = True

                if not avatar_downloaded and avatar_img_url.startswith("http"):
                    try:
                        await asyncio.to_thread(_download_url_to_file, avatar_img_url, avatar_path)
                        avatar_downloaded = True
                    except Exception:  # noqa: BLE001, S110
                        pass

                if not avatar_downloaded or not os.path.exists(avatar_path):
                    # Use local workspace avatar
                    local_avatar = Path("public/images/cards/avatar.jpg").resolve()
                    if local_avatar.exists():
                        avatar_path = str(local_avatar)

                # 3. Try Magic Hour AI Talking Photo (Lip-Sync) if credits permit
                video_bytes: bytes | None = None
                try:
                    # Check credits first to avoid unneeded 402 exceptions
                    def _get_credits() -> int:
                        try:
                            account = self.client.v1.account.list()
                            return getattr(account, "credits", 0) or 0
                        except Exception:  # noqa: BLE001
                            return 0

                    available_credits = await asyncio.to_thread(_get_credits)
                    logger.info("Magic Hour account credits available: %d", available_credits)

                    if available_credits >= 150:
                        logger.info("Attempting full neural talking photo lip-sync with Magic Hour...")

                        def _generate_video() -> Any:
                            return self.client.v1.ai_talking_photo.generate(
                                name=f"Signet Briefing - {avatar_name}",
                                assets={
                                    "image_file_path": avatar_path,
                                    "audio_file_path": audio_file,
                                },
                                start_seconds=0.0,
                                end_seconds=render_duration,
                                wait_for_completion=True,
                                download_outputs=True,
                                download_directory=tmp_dir,
                            )

                        await asyncio.to_thread(_generate_video)
                        for fname in os.listdir(tmp_dir):
                            if fname.lower().endswith((".mp4", ".mov", ".webm")) and "out" not in fname:
                                fpath = os.path.join(tmp_dir, fname)
                                video_bytes = await asyncio.to_thread(_read_file_bytes, fpath)
                                break
                    else:
                        logger.warning(
                            "Magic Hour credits (%d) below requirement (~150). Using avatar speech synthesis with actual voice audio.",
                            available_credits,
                        )
                except ApiError as api_err:
                    logger.warning("Magic Hour talking photo API returned error: %s", api_err)

                # 4. If neural lip sync could not be rendered, build the video with avatar + real speech audio
                if not video_bytes and audio_file and os.path.exists(audio_file):
                    logger.info("Rendering briefing video with avatar and synthesized speech audio...")
                    speech_video_path = os.path.join(tmp_dir, "speech_briefing.mp4")
                    await asyncio.to_thread(
                        _render_avatar_speech_video,
                        avatar_path,
                        audio_file,
                        format,
                        render_duration,
                        speech_video_path,
                    )
                    if os.path.exists(speech_video_path):
                        video_bytes = await asyncio.to_thread(_read_file_bytes, speech_video_path)

                if not video_bytes:
                    logger.warning("Falling back to stub video provider.")
                    return await self._fallback.render(
                        script_text, avatar_config, voice_config, format, captions
                    )

                # Generate poster SVG frame
                poster_svg = f"""<svg xmlns="http://www.w3.org/2000/svg" width="640" height="360" viewBox="0 0 640 360">
  <rect width="640" height="360" fill="#0f172a"/>
  <circle cx="320" cy="160" r="48" fill="#3b82f6"/>
  <polygon points="312,140 336,160 312,180" fill="#ffffff"/>
  <text x="320" y="240" fill="#f8fafc" font-family="sans-serif" font-size="16" text-anchor="middle">{avatar_name}</text>
  <text x="320" y="265" fill="#94a3b8" font-family="sans-serif" font-size="13" text-anchor="middle">Powered by Magic Hour AI</text>
</svg>"""

                return VideoRenderResult(
                    video_bytes=video_bytes,
                    poster_bytes=poster_svg.encode("utf-8"),
                    duration_sec=int(render_duration),
                )

        except (ApiError, OSError, ValueError, KeyError) as e:
            logger.warning(
                "Magic Hour video generation encountered error (%s); falling back to stub video provider.",
                e,
            )
            return await self._fallback.render(
                script_text, avatar_config, voice_config, format, captions
            )
