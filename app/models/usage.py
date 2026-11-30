from datetime import datetime

from sqlalchemy import DateTime, Integer, String
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import BaseWithId


class UsageRecord(BaseWithId):
    __tablename__ = "usage_records"

    workspace_id: Mapped[str] = mapped_column(String(64), index=True, nullable=False)
    period_start: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    period_end: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    videos_generated: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    video_quota: Mapped[int] = mapped_column(Integer, default=100, nullable=False)
    emails_sent: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    email_quota: Mapped[int] = mapped_column(Integer, default=500, nullable=False)
    spend_minor_units: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    currency: Mapped[str] = mapped_column(String(8), default="USD", nullable=False)
