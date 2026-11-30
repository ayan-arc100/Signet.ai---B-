from datetime import UTC, datetime, timedelta

import pytest
from app.models.package import Package
from app.models.project import Project
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession


@pytest.mark.asyncio
async def test_get_analytics_empty_workspace(client: AsyncClient) -> None:
    resp = await client.get("/api/v1/analytics?range=30d")
    assert resp.status_code == 200
    data = resp.json()

    assert data["range"] == "30d"
    assert data["packagesSent"] == 0
    assert data["successRate"] is None  # Must be null, never 0, when no sends exist
    assert data["medianHoursToSend"] is None
    assert len(data["projectsByStatus"]) == 7  # All 7 statuses must be present
    assert len(data["sentOverTime"]) > 0  # Gap-filled buckets must exist


@pytest.mark.asyncio
async def test_get_analytics_with_sends(client: AsyncClient, test_session: AsyncSession) -> None:
    now = datetime.now(UTC)
    project = Project(
        id="proj-analytics-1",
        workspace_id="00000000-0000-0000-0000-000000000001",
        name="Analytics Test Proj",
        status="sent",
    )
    test_session.add(project)

    pkg = Package(
        id="pkg-analytics-1",
        project_id=project.id,
        recipient_snapshot={"name": "Sarah"},
        email_snapshot={"subject": "Briefing"},
        video_snapshot={"url": "test.mp4"},
        report_snapshot={"file": "rep.pdf"},
        status="sent",
        approved_at=now - timedelta(hours=4),
        sent_at=now - timedelta(hours=2),
    )
    test_session.add(pkg)
    await test_session.commit()

    resp = await client.get("/api/v1/analytics?range=7d")
    assert resp.status_code == 200
    data = resp.json()

    assert data["packagesSent"] == 1
    assert data["successRate"] == 1.0
    assert data["medianHoursToSend"] == 2.0
