from collections.abc import AsyncGenerator

import pytest
import pytest_asyncio
from app.models.analysis import Analysis
from app.models.project import Project
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession


@pytest_asyncio.fixture
async def sample_project_with_analysis(test_session: AsyncSession) -> AsyncGenerator[Project, None]:
    project = Project(
        id="proj-script-test-1",
        workspace_id="00000000-0000-0000-0000-000000000001",
        name="Script Test Project",
        status="draft",
    )
    test_session.add(project)

    analysis = Analysis(
        id="ana-script-test-1",
        project_id=project.id,
        executive_summary="Summary of findings for script generation testing.",
        key_insights=[{"id": "i1", "title": "Growth", "detail": "Strong quarterly performance."}],
        talking_points=[{"id": "tp1", "order": 1, "text": "Highlight primary growth areas.", "included": True}],
        edited_by_user=False,
    )
    test_session.add(analysis)

    await test_session.commit()
    await test_session.refresh(project)
    yield project


@pytest.mark.asyncio
async def test_generate_script_success(client: AsyncClient, sample_project_with_analysis: Project) -> None:
    resp = await client.post(f"/api/v1/projects/{sample_project_with_analysis.id}/script")
    assert resp.status_code == 200
    data = resp.json()

    assert data["kind"] == "script"
    assert data["status"] in ("queued", "running", "succeeded")
    assert "id" in data


@pytest.mark.asyncio
async def test_generate_script_missing_analysis(client: AsyncClient, test_session: AsyncSession) -> None:
    project = Project(
        id="proj-no-analysis",
        workspace_id="00000000-0000-0000-0000-000000000001",
        name="No Analysis Project",
        status="draft",
    )
    test_session.add(project)
    await test_session.commit()

    resp = await client.post(f"/api/v1/projects/{project.id}/script")
    assert resp.status_code == 400
    err = resp.json()
    assert err["code"] == "INCOMPLETE_PROJECT"
