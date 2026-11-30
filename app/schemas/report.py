from datetime import datetime
from typing import Literal

from app.schemas.common import CamelModel


class ReportSchema(CamelModel):
    id: str
    file_name: str
    file_type: Literal["pdf", "docx"]
    size_bytes: int
    page_count: int | None = None
    uploaded_at: datetime
    status: Literal["uploading", "parsing", "parsed", "failed"]
    excerpt: str | None = None
    storage_url: str | None = None
