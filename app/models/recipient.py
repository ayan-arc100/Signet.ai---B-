from typing import Any

from sqlalchemy import ForeignKey, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import BaseWithId, JSONType


class Recipient(BaseWithId):
    __tablename__ = "recipients"

    workspace_id: Mapped[str] = mapped_column(String(64), index=True, nullable=False)
    project_id: Mapped[str | None] = mapped_column(
        String(64),
        ForeignKey("projects.id", ondelete="CASCADE"),
        unique=True,
        nullable=True,
    )
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    role: Mapped[str] = mapped_column(String(255), nullable=False)
    company: Mapped[str] = mapped_column(String(255), nullable=False)
    email: Mapped[str] = mapped_column(String(255), nullable=False)
    industry: Mapped[str | None] = mapped_column(String(255), nullable=True)
    business_priorities: Mapped[list[str]] = mapped_column(
        JSONType,
        default=list,
        nullable=False,
    )
    personalisation: Mapped[str] = mapped_column(String(32), default="medium", nullable=False)

    project = relationship("Project", back_populates="recipient")


class SavedRecipient(BaseWithId):
    __tablename__ = "saved_recipients"

    workspace_id: Mapped[str] = mapped_column(String(64), index=True, nullable=False)
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    role: Mapped[str] = mapped_column(String(255), nullable=False)
    company: Mapped[str] = mapped_column(String(255), nullable=False)
    email: Mapped[str] = mapped_column(String(255), nullable=False)
    industry: Mapped[str | None] = mapped_column(String(255), nullable=True)
    business_priorities: Mapped[list[Any]] = mapped_column(
        JSONType,
        default=list,
        nullable=False,
    )
    personalisation: Mapped[str] = mapped_column(String(32), default="medium", nullable=False)
