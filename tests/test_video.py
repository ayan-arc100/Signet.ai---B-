from collections.abc import AsyncGenerator

import pytest
import pytest_asyncio
from app.models.project import Project
from app.models.script import Script
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession


@pytest_asyncio.fixture
async def sample_project_with_script(test_session: AsyncSession) -> AsyncGenerator[Project, None]:
    project = Project(
        id="proj-video-test-1",
        workspace_id="00000000-0000-0000-0000-000000000001",
        name="Video Test Project",
        status="draft",
    )
    test_session.add(project)

    script = Script(
        id="scr-video-test-1",
        project_id=project.id,
        body="Hello, here is your executive overview video script.",
        estimated_duration_sec=30,
        style_id="default-style",
        edited_by_user=False,
    )
    test_session.add(script)

    await test_session.commit()
    await test_session.refresh(project)
    yield project


@pytest.mark.asyncio
async def test_generate_video_success(client: AsyncClient, sample_project_with_script: Project) -> None:
    opts = {
        "avatarId": "preset-avatar-sarah",
        "voiceId": "preset-voice-warm",
        "format": "landscape",
        "captions": True,
    }
    resp = await client.post(f"/api/v1/projects/{sample_project_with_script.id}/video", json=opts)
    assert resp.status_code == 200
    data = resp.json()

    assert data["kind"] == "video"
    assert data["status"] in ("queued", "running", "succeeded")
    assert "id" in data


@pytest.mark.asyncio
async def test_generate_video_missing_script(client: AsyncClient, test_session: AsyncSession) -> None:
    project = Project(
        id="proj-no-script",
        workspace_id="00000000-0000-0000-0000-000000000001",
        name="No Script Project",
        status="draft",
    )
    test_session.add(project)
    await test_session.commit()

    opts = {
        "avatarId": "preset-avatar-sarah",
        "voiceId": "preset-voice-warm",
    }
    resp = await client.post(f"/api/v1/projects/{project.id}/video", json=opts)
    assert resp.status_code == 400
    err = resp.json()
    assert err["code"] == "INCOMPLETE_PROJECT"
