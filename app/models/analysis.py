from datetime import datetime
from typing import Any

from sqlalchemy import Boolean, DateTime, ForeignKey, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import BaseWithId, JSONType, utc_now


class Analysis(BaseWithId):
    __tablename__ = "analyses"

    project_id: Mapped[str] = mapped_column(
        String(64),
        ForeignKey("projects.id", ondelete="CASCADE"),
        unique=True,
        nullable=False,
    )
    executive_summary: Mapped[str] = mapped_column(Text, nullable=False)
    key_insights: Mapped[list[Any]] = mapped_column(JSONType, default=list, nullable=False)
    talking_points: Mapped[list[Any]] = mapped_column(JSONType, default=list, nullable=False)
    generated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=utc_now,
        nullable=False,
    )
    edited_by_user: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)

    project = relationship("Project", back_populates="analysis")
