import uuid
from datetime import UTC, datetime, timedelta

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.usage import UsageRecord
from app.schemas.usage import UsageSchema


class UsageService:
    @staticmethod
    async def get_usage(
        db: AsyncSession,
        workspace_id: str,
    ) -> UsageSchema:
        now = datetime.now(UTC)
        stmt = (
            select(UsageRecord)
            .where(UsageRecord.workspace_id == workspace_id)
            .order_by(UsageRecord.period_start.desc())
        )
        res = await db.execute(stmt)
        record = res.scalar_one_or_none()

        if not record:
            # Create standard current month record
            start = now.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
            end = (start + timedelta(days=32)).replace(day=1) - timedelta(seconds=1)
            record = UsageRecord(
                id=str(uuid.uuid4()),
                workspace_id=workspace_id,
                period_start=start,
                period_end=end,
                videos_generated=0,
                video_quota=100,
                emails_sent=0,
                email_quota=500,
                spend_minor_units=0,
                currency="USD",
            )
            db.add(record)
            await db.commit()
            await db.refresh(record)

        return UsageSchema(
            period_start=record.period_start.isoformat(),
            period_end=record.period_end.isoformat(),
            videos_generated=record.videos_generated,
            video_quota=record.video_quota,
            emails_sent=record.emails_sent,
            email_quota=record.email_quota,
            spend_minor_units=record.spend_minor_units,
            currency=record.currency,
        )
