from app.schemas.common import CamelModel


class EmailDraftSchema(CamelModel):
    id: str
    project_id: str
    subject: str
    greeting: str
    body: str
    cta_id: str
    signature_id: str
    edited_by_user: bool
