from app.schemas.analysis import AnalysisSchema, InsightSchema, TalkingPointSchema
from app.schemas.analytics import (
    AnalyticsRange,
    AnalyticsSummarySchema,
    StatusCount,
    TimeSeriesBucket,
)
from app.schemas.common import CamelModel
from app.schemas.email_draft import EmailDraftSchema
from app.schemas.job import JobError, JobSchema
from app.schemas.package import PackageSchema, PackageStatus
from app.schemas.preset import CreatePresetInput, PresetInput, PresetKind, PresetSchema
from app.schemas.project import (
    CreateProjectInput,
    DashboardStatsSchema,
    ProjectSchema,
    ProjectStatus,
)
from app.schemas.recipient import PersonalisationLevel, RecipientInput, RecipientSchema
from app.schemas.report import ReportSchema
from app.schemas.script import ScriptSchema
from app.schemas.settings import (
    RetentionSettingsPatch,
    RetentionSettingsSchema,
    TrackingSettingsPatch,
    TrackingSettingsSchema,
    WorkspaceSettingsPatch,
    WorkspaceSettingsSchema,
)
from app.schemas.usage import UsageSchema
from app.schemas.video import VideoAssetSchema, VideoFormat, VideoOptionsInput

__all__ = [
    "AnalysisSchema",
    "AnalyticsRange",
    "AnalyticsSummarySchema",
    "CamelModel",
    "CreatePresetInput",
    "CreateProjectInput",
    "DashboardStatsSchema",
    "EmailDraftSchema",
    "InsightSchema",
    "JobError",
    "JobSchema",
    "PackageSchema",
    "PackageStatus",
    "PersonalisationLevel",
    "PresetInput",
    "PresetKind",
    "PresetSchema",
    "ProjectSchema",
    "ProjectStatus",
    "RecipientInput",
    "RecipientSchema",
    "ReportSchema",
    "RetentionSettingsPatch",
    "RetentionSettingsSchema",
    "ScriptSchema",
    "StatusCount",
    "TalkingPointSchema",
    "TimeSeriesBucket",
    "TrackingSettingsPatch",
    "TrackingSettingsSchema",
    "UsageSchema",
    "VideoAssetSchema",
    "VideoFormat",
    "VideoOptionsInput",
    "WorkspaceSettingsPatch",
    "WorkspaceSettingsSchema",
]
