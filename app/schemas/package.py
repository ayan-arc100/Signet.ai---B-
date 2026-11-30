from datetime import datetime
from typing import Any, Literal

from app.schemas.common import CamelModel

PackageStatus = Literal["assembling", "ready", "approved", "sending", "sent", "failed"]


class PackageSchema(CamelModel):
    id: str
    project_id: str
    recipient: dict[str, Any]
    email: dict[str, Any]
    video: dict[str, Any]
    report_attachment: dict[str, Any]
    approved_at: datetime | None = None
    approved_by: str | None = None
    sent_at: datetime | None = None
    status: PackageStatus
