from typing import Any

from sqlalchemy import String
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base
from app.models.base import JSONType


def default_tracking() -> dict[str, Any]:
    return {
        "opens": False,
        "clicks": False,
        "discloseToRecipient": False,
    }


def default_retention() -> dict[str, Any]:
    return {
        "reportDays": 0,
        "packageDays": 0,
        "purgeRecipientWithProject": False,
    }


class WorkspaceSettings(Base):
    __tablename__ = "workspace_settings"

    workspace_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    tracking: Mapped[dict[str, Any]] = mapped_column(
        JSONType,
        default=default_tracking,
        nullable=False,
    )
    retention: Mapped[dict[str, Any]] = mapped_column(
        JSONType,
        default=default_retention,
        nullable=False,
    )
