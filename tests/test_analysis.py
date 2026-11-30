from collections.abc import AsyncGenerator

import pytest
import pytest_asyncio
from app.models.project import Project
from app.models.report import Report
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession


@pytest_asyncio.fixture
async def sample_project_with_report(test_session: AsyncSession) -> AsyncGenerator[Project, None]:
    project = Project(
        id="proj-analysis-test-1",
        workspace_id="00000000-0000-0000-0000-000000000001",
        name="Analysis Test Project",
        status="draft",
    )
    test_session.add(project)

    report = Report(
        id="rep-analysis-test-1",
        project_id=project.id,
        file_name="annual_report.pdf",
        file_type="pdf",
        size_bytes=1024,
        status="parsed",
        excerpt="The company achieved strong revenue growth with high operational efficiency.",
    )
    test_session.add(report)

    await test_session.commit()
    await test_session.refresh(project)
    yield project


@pytest.mark.asyncio
async def test_analyze_report(client: AsyncClient, sample_project_with_report: Project) -> None:
    recipient_payload = {
        "name": "Sarah Connor",
        "role": "VP Operations",
        "company": "Cyberdyne Systems",
        "email": "sarah@cyberdyne.com",
        "industry": "Robotics",
        "businessPriorities": ["Security", "Efficiency"],
        "personalisation": "high",
    }

    resp = await client.post(
        f"/api/v1/projects/{sample_project_with_report.id}/analyze",
        json=recipient_payload,
    )
    assert resp.status_code == 200
    data = resp.json()

    assert data["kind"] == "analysis"
    assert data["status"] in ("queued", "running", "succeeded")
    assert "id" in data


@pytest.mark.asyncio
async def test_analyze_report_missing_report(client: AsyncClient, test_session: AsyncSession) -> None:
    project = Project(
        id="proj-without-report",
        workspace_id="00000000-0000-0000-0000-000000000001",
        name="No Report Project",
        status="draft",
    )
    test_session.add(project)
    await test_session.commit()

    recipient_payload = {
        "name": "Alex",
        "role": "Director",
        "company": "Acme",
        "email": "alex@acme.com",
    }

    resp = await client.post(
        f"/api/v1/projects/{project.id}/analyze",
        json=recipient_payload,
    )
    assert resp.status_code == 400
    err = resp.json()
    assert err["code"] == "INCOMPLETE_PROJECT"
