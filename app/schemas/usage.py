from app.schemas.common import CamelModel


class UsageSchema(CamelModel):
    period_start: str
    period_end: str
    videos_generated: int
    video_quota: int
    emails_sent: int
    email_quota: int
    spend_minor_units: int
    currency: str

