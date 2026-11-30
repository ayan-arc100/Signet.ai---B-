from sqlalchemy import Boolean, ForeignKey, Integer, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import BaseWithId


class VideoAsset(BaseWithId):
    __tablename__ = "video_assets"

    project_id: Mapped[str] = mapped_column(
        String(64),
        ForeignKey("projects.id", ondelete="CASCADE"),
        unique=True,
        nullable=False,
    )
    job_id: Mapped[str] = mapped_column(String(64), nullable=False)
    avatar_id: Mapped[str] = mapped_column(String(64), nullable=False)
    voice_id: Mapped[str] = mapped_column(String(64), nullable=False)
    format: Mapped[str] = mapped_column(String(32), default="landscape", nullable=False)
    captions: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    branding_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    playback_url: Mapped[str | None] = mapped_column(String(1024), nullable=True)
    poster_url: Mapped[str | None] = mapped_column(String(1024), nullable=True)
    duration_sec: Mapped[int | None] = mapped_column(Integer, nullable=True)

    project = relationship("Project", back_populates="video")
