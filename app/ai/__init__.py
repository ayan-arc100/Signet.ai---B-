from app.ai.base import (
    AnalysisResult,
    EmailResult,
    ScriptResult,
    TextAIProvider,
    VideoProvider,
    VideoRenderResult,
)
from app.ai.gemini import GeminiProvider
from app.ai.gemini_video import GeminiVideoProvider
from app.ai.magic_hour import MagicHourVideoProvider
from app.ai.stub import StubTextProvider
from app.ai.stub_video import StubVideoProvider
from app.config import settings

_text_provider: TextAIProvider | None = None
_video_provider: VideoProvider | None = None


def get_text_provider() -> TextAIProvider:
    global _text_provider
    if _text_provider is None:
        gemini_key = settings.GEMINI_API_KEY_2 or settings.GEMINI_API_KEY
        if settings.AI_PROVIDER == "gemini" and gemini_key:
            _text_provider = GeminiProvider(api_key=gemini_key)
        elif settings.AI_PROVIDER == "stub":
            _text_provider = StubTextProvider()
        else:
            # Fallback to stub if provider key is missing
            _text_provider = StubTextProvider()
    return _text_provider


def get_video_provider() -> VideoProvider:
    global _video_provider
    if _video_provider is None:
        if settings.VIDEO_PROVIDER == "stub":
            _video_provider = StubVideoProvider()
        else:
            _video_provider = GeminiVideoProvider()
    return _video_provider


__all__ = [
    "AnalysisResult",
    "EmailResult",
    "GeminiProvider",
    "MagicHourVideoProvider",
    "ScriptResult",
    "StubTextProvider",
    "StubVideoProvider",
    "TextAIProvider",
    "VideoProvider",
    "VideoRenderResult",
    "get_text_provider",
    "get_video_provider",
]
