from typing import Literal

from app.schemas.common import CamelModel
from app.schemas.project import ProjectStatus

AnalyticsRange = Literal["7d", "30d", "90d", "all"]


class TimeSeriesBucket(CamelModel):
    bucket_start: str
    count: int


class StatusCount(CamelModel):
    status: ProjectStatus
    count: int


class AnalyticsSummarySchema(CamelModel):
    range: AnalyticsRange
    from_date: str
    to_date: str
    packages_sent: int
    videos_generated: int
    emails_sent: int
    sends_failed: int
    success_rate: float | None = None
    median_hours_to_send: float | None = None
    sent_over_time: list[TimeSeriesBucket]
    bucket: Literal["day", "week"]
    projects_by_status: list[StatusCount]

