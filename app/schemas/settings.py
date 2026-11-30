from app.schemas.common import CamelModel


class TrackingSettingsSchema(CamelModel):
    opens: bool = False
    clicks: bool = False
    disclose_to_recipient: bool = False


class RetentionSettingsSchema(CamelModel):
    report_days: int = 0
    package_days: int = 0
    purge_recipient_with_project: bool = False


class WorkspaceSettingsSchema(CamelModel):
    tracking: TrackingSettingsSchema
    retention: RetentionSettingsSchema


class TrackingSettingsPatch(CamelModel):
    opens: bool | None = None
    clicks: bool | None = None
    disclose_to_recipient: bool | None = None


class RetentionSettingsPatch(CamelModel):
    report_days: int | None = None
    package_days: int | None = None
    purge_recipient_with_project: bool | None = None


class WorkspaceSettingsPatch(CamelModel):
    tracking: TrackingSettingsPatch | None = None
    retention: RetentionSettingsPatch | None = None

