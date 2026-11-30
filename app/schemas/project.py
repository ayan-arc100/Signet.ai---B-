from datetime import datetime
from typing import Literal

from app.schemas.analysis import AnalysisSchema
from app.schemas.common import CamelModel
from app.schemas.email_draft import EmailDraftSchema
from app.schemas.package import PackageSchema
from app.schemas.recipient import RecipientSchema
from app.schemas.report import ReportSchema
from app.schemas.script import ScriptSchema
from app.schemas.video import VideoAssetSchema

ProjectStatus = Literal[
    "draft",
    "analysing",
    "video_pending",
    "email_pending",
    "ready_for_review",
    "sent",
    "failed",
]


class ProjectSchema(CamelModel):
    id: str
    name: str
    status: ProjectStatus
    created_at: datetime
    updated_at: datetime
    report: ReportSchema | None = None
    recipient: RecipientSchema | None = None
    analysis: AnalysisSchema | None = None
    script: ScriptSchema | None = None
    video: VideoAssetSchema | None = None
    email: EmailDraftSchema | None = None
    package: PackageSchema | None = None


class CreateProjectInput(CamelModel):
    name: str | None = None


class SaveDraftRecipientInput(CamelModel):
    name: str | None = None
    role: str | None = None
    company: str | None = None
    email: str | None = None
    industry: str | None = None
    business_priorities: list[str] | None = None
    personalisation: str | None = "medium"


class SaveDraftEmailInput(CamelModel):
    subject: str | None = None
    greeting: str | None = None
    body: str | None = None
    cta_id: str | None = None
    signature_id: str | None = None


class SaveDraftInput(CamelModel):
    name: str | None = None
    avatar_id: str | None = None
    voice_id: str | None = None
    video_format: str | None = None
    playback_url: str | None = None
    poster_url: str | None = None
    recipient: SaveDraftRecipientInput | None = None
    script: str | None = None
    email: SaveDraftEmailInput | None = None
    report_file_name: str | None = None
    notes: str | None = None


class DashboardStatsSchema(CamelModel):
    active_projects: int
    videos_generated: int
    emails_sent: int
