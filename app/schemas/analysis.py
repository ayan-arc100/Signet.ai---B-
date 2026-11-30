import uuid
from datetime import UTC, datetime

from pydantic import Field

from app.schemas.common import CamelModel


class InsightSchema(CamelModel):
    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    title: str
    detail: str


class TalkingPointSchema(CamelModel):
    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    order: int = 1
    text: str
    included: bool = True


class AnalysisSchema(CamelModel):
    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    project_id: str = ""
    executive_summary: str
    key_insights: list[InsightSchema] = Field(default_factory=list)
    talking_points: list[TalkingPointSchema] = Field(default_factory=list)
    generated_at: datetime = Field(default_factory=lambda: datetime.now(UTC))
    edited_by_user: bool = False
