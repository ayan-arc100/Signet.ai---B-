from collections.abc import AsyncGenerator

import pytest
import pytest_asyncio
from app.models.project import Project
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession


@pytest_asyncio.fixture
async def sample_project(test_session: AsyncSession) -> AsyncGenerator[Project, None]:
    project = Project(
        id="proj-upload-test-1",
        workspace_id="00000000-0000-0000-0000-000000000001",
        name="Upload Test Project",
        status="draft",
    )
    test_session.add(project)
    await test_session.commit()
    await test_session.refresh(project)
    yield project


@pytest.mark.asyncio
async def test_upload_report_and_poll_job(client: AsyncClient, sample_project: Project) -> None:
    # 1. Upload mock report file
    files = {
        "file": ("report.pdf", b"%PDF-1.4 mock pdf content", "application/pdf"),
    }
    resp = await client.post(f"/api/v1/projects/{sample_project.id}/report", files=files)
    assert resp.status_code == 200
    data = resp.json()

    assert data["kind"] == "parse"
    assert data["status"] in ("queued", "running", "succeeded")
    job_id = data["id"]

    # 2. Poll job endpoint
    job_resp = await client.get(f"/api/v1/jobs/{job_id}")
    assert job_resp.status_code == 200
    job_data = job_resp.json()
    assert job_data["id"] == job_id
    assert job_data["kind"] == "parse"


@pytest.mark.asyncio
async def test_upload_report_invalid_type(client: AsyncClient, sample_project: Project) -> None:
    files = {
        "file": ("notes.txt", b"plain text is not supported", "text/plain"),
    }
    resp = await client.post(f"/api/v1/projects/{sample_project.id}/report", files=files)
    assert resp.status_code == 400
    err = resp.json()
    assert err["code"] == "INVALID_FILE_TYPE"


@pytest.mark.asyncio
async def test_cancel_job(client: AsyncClient, sample_project: Project) -> None:
    files = {
        "file": ("report.pdf", b"%PDF-1.4 mock content", "application/pdf"),
    }
    resp = await client.post(f"/api/v1/projects/{sample_project.id}/report", files=files)
    job_id = resp.json()["id"]

    cancel_resp = await client.post(f"/api/v1/jobs/{job_id}/cancel")
    assert cancel_resp.status_code == 200
    cancel_data = cancel_resp.json()
    assert cancel_data["status"] == "failed"
    assert cancel_data["error"]["code"] == "CANCELLED"
