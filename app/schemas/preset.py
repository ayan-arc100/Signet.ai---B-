from datetime import datetime
from typing import Any, Literal

from pydantic import Field

from app.schemas.common import CamelModel

PresetKind = Literal[
    "avatar",
    "voice",
    "scriptStyle",
    "videoTemplate",
    "branding",
    "cta",
    "signature",
    "segment",
]


class PresetSchema(CamelModel):
    id: str
    kind: PresetKind
    name: str
    description: str | None = None
    is_default: bool
    thumbnail_url: str | None = None
    config: dict[str, Any] = Field(default_factory=dict)
    archived_at: datetime | None = None


class PresetInput(CamelModel):
    name: str
    description: str | None = None
    config: dict[str, Any] | None = None


class CreatePresetInput(CamelModel):
    kind: PresetKind
    name: str
    description: str | None = None
    thumbnail_url: str | None = None
    config: dict[str, Any] = Field(default_factory=dict)
