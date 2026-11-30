import uuid
from typing import Literal

from pydantic import Field

from app.schemas.common import CamelModel

PersonalisationLevel = Literal["low", "medium", "high"]


class RecipientSchema(CamelModel):
    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    name: str
    role: str
    company: str
    email: str
    industry: str | None = None
    business_priorities: list[str] = Field(default_factory=list)
    personalisation: PersonalisationLevel = "medium"


class RecipientInput(CamelModel):
    id: str | None = None
    name: str
    role: str
    company: str
    email: str
    industry: str | None = None
    business_priorities: list[str] = Field(default_factory=list)
    personalisation: PersonalisationLevel = "medium"
