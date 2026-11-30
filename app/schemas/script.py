from app.schemas.common import CamelModel


class ScriptSchema(CamelModel):
    id: str
    project_id: str
    body: str
    estimated_duration_sec: int
    style_id: str
    edited_by_user: bool
