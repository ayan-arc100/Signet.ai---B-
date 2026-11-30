import statistics
from datetime import UTC, datetime, timedelta
from typing import Literal

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.package import Package
from app.models.project import Project
from app.models.video import VideoAsset
from app.schemas.analytics import (
    AnalyticsRange,
    AnalyticsSummarySchema,
    StatusCount,
    TimeSeriesBucket,
)
from app.schemas.project import ProjectStatus

ALL_PROJECT_STATUSES: list[ProjectStatus] = [
    "draft",
    "analysing",
    "video_pending",
    "email_pending",
    "ready_for_review",
    "sent",
    "failed",
]


class AnalyticsService:
    @staticmethod
    async def get_analytics(
        db: AsyncSession,
        workspace_id: str,
        range_param: AnalyticsRange = "30d",
    ) -> AnalyticsSummarySchema:
        now = datetime.now(UTC)

        # 1. Determine date bounds & bucket frequency
        if range_param == "7d":
            from_dt = now - timedelta(days=7)
            bucket_type: Literal["day", "week"] = "day"
        elif range_param == "30d":
            from_dt = now - timedelta(days=30)
            bucket_type = "day"
        elif range_param == "90d":
            from_dt = now - timedelta(days=90)
            bucket_type = "week"
        else:  # "all"
            from_dt = now - timedelta(days=365)
            bucket_type = "week"

        # 2. Present-tense Project counts by Status (Every status represented, not filtered by range)
        status_stmt = (
            select(Project.status, func.count(Project.id))
            .where(Project.workspace_id == workspace_id)
            .group_by(Project.status)
        )
        status_res = await db.execute(status_stmt)
        status_map = dict(status_res.all())

        projects_by_status = [
            StatusCount(
                status=st,
                count=int(status_map.get(st, 0)),
            )
            for st in ALL_PROJECT_STATUSES
        ]

        # 3. Query Packages in time range for the workspace
        pkg_stmt = (
            select(Package)
            .join(Project, Package.project_id == Project.id)
            .where(
                Project.workspace_id == workspace_id,
                Package.sent_at.is_not(None),
                Package.sent_at >= from_dt,
                Package.sent_at <= now,
            )
            .order_by(Package.sent_at.asc())
        )
        pkg_res = await db.execute(pkg_stmt)
        packages = pkg_res.scalars().all()

        packages_sent = sum(1 for p in packages if p.status == "sent")
        sends_failed = sum(1 for p in packages if p.status == "failed")
        total_sends = packages_sent + sends_failed

        # Success rate (null if no sends)
        success_rate = (packages_sent / total_sends) if total_sends > 0 else None

        # Median hours to send
        durations: list[float] = []
        for p in packages:
            if p.sent_at and p.approved_at:
                delta_hours = (p.sent_at - p.approved_at).total_seconds() / 3600.0
                if delta_hours >= 0:
                    durations.append(delta_hours)

        median_hours = statistics.median(durations) if durations else None

        # 4. Count videos generated in range
        vid_stmt = (
            select(func.count(VideoAsset.id))
            .join(Project, VideoAsset.project_id == Project.id)
            .where(
                Project.workspace_id == workspace_id,
                VideoAsset.playback_url.is_not(None),
            )
        )
        vid_res = await db.execute(vid_stmt)
        videos_generated = vid_res.scalar() or 0

        # 5. Build gap-filled time series buckets
        buckets: list[TimeSeriesBucket] = []
        step = timedelta(days=1) if bucket_type == "day" else timedelta(weeks=1)
        curr = from_dt

        while curr <= now:
            bucket_end = curr + step
            count = sum(1 for p in packages if p.sent_at and curr <= p.sent_at < bucket_end and p.status == "sent")
            buckets.append(
                TimeSeriesBucket(
                    bucket_start=curr.date().isoformat(),
                    count=count,
                )
            )
            curr += step

        return AnalyticsSummarySchema(
            range=range_param,
            from_date=from_dt.date().isoformat(),
            to_date=now.date().isoformat(),
            packages_sent=packages_sent,
            videos_generated=videos_generated,
            emails_sent=packages_sent,  # Every sent package contains an email
            sends_failed=sends_failed,
            success_rate=round(success_rate, 4) if success_rate is not None else None,
            median_hours_to_send=round(median_hours, 2) if median_hours is not None else None,
            sent_over_time=buckets,
            bucket=bucket_type,
            projects_by_status=projects_by_status,
        )
