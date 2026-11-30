from typing import Generic, Literal, TypeVar

from app.schemas.common import CamelModel

T = TypeVar("T")


class JobError(CamelModel):
    code: str
    message: str
    retryable: bool = False


class JobSchema(CamelModel, Generic[T]):
    id: str
    kind: Literal["parse", "analysis", "script", "video", "email", "send"]
    status: Literal["queued", "running", "succeeded", "failed"]
    progress: int
    stage: str
    result: T | None = None
    error: JobError | None = None
    started_at: str
    finished_at: str | None = None
