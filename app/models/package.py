from datetime import datetime
from typing import Any

from sqlalchemy import DateTime, ForeignKey, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import BaseWithId, JSONType


class Package(BaseWithId):
    __tablename__ = "packages"

    project_id: Mapped[str] = mapped_column(
        String(64),
        ForeignKey("projects.id", ondelete="CASCADE"),
        unique=True,
        nullable=False,
    )
    recipient_snapshot: Mapped[dict[str, Any]] = mapped_column(JSONType, nullable=False)
    email_snapshot: Mapped[dict[str, Any]] = mapped_column(JSONType, nullable=False)
    video_snapshot: Mapped[dict[str, Any]] = mapped_column(JSONType, nullable=False)
    report_snapshot: Mapped[dict[str, Any]] = mapped_column(JSONType, nullable=False)
    approved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    approved_by: Mapped[str | None] = mapped_column(String(255), nullable=True)
    sent_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    status: Mapped[str] = mapped_column(String(32), default="assembling", nullable=False)

    project = relationship("Project", back_populates="package")

    @property
    def recipient(self) -> dict[str, Any]:
        return self.recipient_snapshot

    @property
    def email(self) -> dict[str, Any]:
        return self.email_snapshot

    @property
    def video(self) -> dict[str, Any]:
        return self.video_snapshot

    @property
    def report_attachment(self) -> dict[str, Any]:
        return self.report_snapshot
