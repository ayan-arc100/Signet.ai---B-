from collections.abc import AsyncGenerator

import pytest
import pytest_asyncio
from app.models.project import Project
from app.models.recipient import Recipient
from app.models.script import Script
from app.models.video import VideoAsset
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession


@pytest_asyncio.fixture
async def sample_project_ready_for_email(test_session: AsyncSession) -> AsyncGenerator[Project, None]:
    project = Project(
        id="proj-email-test-1",
        workspace_id="00000000-0000-0000-0000-000000000001",
        name="Email Test Project",
        status="draft",
    )
    test_session.add(project)

    recipient = Recipient(
        id="rec-email-test-1",
        workspace_id=project.workspace_id,
        project_id=project.id,
        name="Logan Roy",
        role="CEO",
        company="Waystar Royco",
        email="logan@waystar.com",
    )
    test_session.add(recipient)

    script = Script(
        id="scr-email-test-1",
        project_id=project.id,
        body="Executive briefing script for Logan.",
        estimated_duration_sec=35,
        style_id="default-style",
        edited_by_user=False,
    )
    test_session.add(script)

    video = VideoAsset(
        id="vid-email-test-1",
        project_id=project.id,
        job_id="job-vid-1",
        avatar_id="avatar-1",
        voice_id="voice-1",
        format="landscape",
        captions=True,
        poster_url="posters/proj-email-test-1/vid.svg",
    )
    test_session.add(video)

    await test_session.commit()
    await test_session.refresh(project)
    yield project


@pytest.mark.asyncio
async def test_generate_email_success(client: AsyncClient, sample_project_ready_for_email: Project) -> None:
    resp = await client.post(f"/api/v1/projects/{sample_project_ready_for_email.id}/email")
    assert resp.status_code == 200
    data = resp.json()

    assert data["kind"] == "email"
    assert data["status"] in ("queued", "running", "succeeded")
    assert "id" in data


@pytest.mark.asyncio
async def test_generate_email_incomplete_project(client: AsyncClient, test_session: AsyncSession) -> None:
    project = Project(
        id="proj-missing-assets",
        workspace_id="00000000-0000-0000-0000-000000000001",
        name="Incomplete Project",
        status="draft",
    )
    test_session.add(project)
    await test_session.commit()

    resp = await client.post(f"/api/v1/projects/{project.id}/email")
    assert resp.status_code == 400
    err = resp.json()
    assert err["code"] == "INCOMPLETE_PROJECT"
