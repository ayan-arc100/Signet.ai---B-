from abc import ABC, abstractmethod
from typing import Any, Literal

from app.schemas.analysis import AnalysisSchema
from app.schemas.common import CamelModel
from app.schemas.recipient import RecipientSchema


class AnalysisResult(CamelModel):
    executive_summary: str
    key_insights: list[dict[str, Any]]
    talking_points: list[dict[str, Any]]


class ScriptResult(CamelModel):
    script_text: str
    estimated_duration_sec: int


class EmailResult(CamelModel):
    subject: str
    greeting: str
    body: str


class VideoRenderResult(CamelModel):
    video_bytes: bytes
    poster_bytes: bytes
    duration_sec: int


class TextAIProvider(ABC):
    """Abstract interface for AI text generation (analysis, script, email)."""

    @abstractmethod
    async def analyze_report(
        self,
        report_text: str,
        recipient: RecipientSchema,
    ) -> AnalysisResult:
        """Returns structured analysis: executive summary, insights, and talking points."""

    @abstractmethod
    async def generate_script(
        self,
        analysis: AnalysisSchema,
        style_config: dict[str, Any],
    ) -> ScriptResult:
        """Generates video script and estimated duration based on analysis."""

    @abstractmethod
    async def generate_email(
        self,
        project_context: dict[str, Any],
    ) -> EmailResult:
        """Generates email draft given project context."""

    @abstractmethod
    async def scan_report_and_generate_script(
        self, report_text: str, file_name: str = "", presenter_name: str = ""
    ) -> dict[str, Any]:
        """Scan report and generate subject, insights list, and spoken script with user intro."""


class VideoProvider(ABC):
    """Abstract interface for AI video rendering."""

    @abstractmethod
    async def render(
        self,
        script_text: str,
        avatar_config: dict[str, Any],
        voice_config: dict[str, Any],
        format: Literal["landscape", "portrait", "square"] = "landscape",
        captions: bool = True,
        resolution: Literal["1080p", "720p"] = "720p",
        background_prompt: str | None = None,
    ) -> VideoRenderResult:
        """Returns rendered video and poster frame."""
