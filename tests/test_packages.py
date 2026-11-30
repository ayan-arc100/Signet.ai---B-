from collections.abc import AsyncGenerator

import pytest
import pytest_asyncio
from app.models.analysis import Analysis
from app.models.email_draft import EmailDraft
from app.models.project import Project
from app.models.recipient import Recipient
from app.models.report import Report
from app.models.video import VideoAsset
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession


@pytest_asyncio.fixture
async def sample_project_complete(test_session: AsyncSession) -> AsyncGenerator[Project, None]:
    project = Project(
        id="proj-pkg-test-1",
        workspace_id="00000000-0000-0000-0000-000000000001",
        name="Complete Project for Package Test",
        status="draft",
    )
    test_session.add(project)

    report = Report(
        id="rep-pkg-1",
        project_id=project.id,
        file_name="quarterly_report.pdf",
        file_type="pdf",
        size_bytes=2048,
        status="parsed",
        excerpt="Quarterly performance overview.",
    )
    test_session.add(report)

    recipient = Recipient(
        id="rec-pkg-1",
        workspace_id=project.workspace_id,
        project_id=project.id,
        name="Kendall Roy",
        role="COO",
        company="Waystar Royco",
        email="kendall@waystar.com",
    )
    test_session.add(recipient)

    analysis = Analysis(
        id="ana-pkg-1",
        project_id=project.id,
        executive_summary="Executive summary for package.",
        key_insights=[{"id": "i1", "title": "Efficiency", "detail": "High efficiency"}],
        talking_points=[{"id": "t1", "order": 1, "text": "Point 1", "included": True}],
        edited_by_user=False,
    )
    test_session.add(analysis)

    video = VideoAsset(
        id="vid-pkg-1",
        project_id=project.id,
        job_id="job-vid-pkg-1",
        avatar_id="avatar-1",
        voice_id="voice-1",
        format="landscape",
        captions=True,
        playback_url="videos/proj-pkg-test-1/vid.mp4",
        poster_url="posters/proj-pkg-test-1/vid.svg",
    )
    test_session.add(video)

    email = EmailDraft(
        id="eml-pkg-1",
        project_id=project.id,
        subject="Your Quarterly Briefing",
        greeting="Hi Kendall,",
        body="Here is your video summary.",
        cta_id="cta-1",
        signature_id="sig-1",
        edited_by_user=False,
    )
    test_session.add(email)

    await test_session.commit()
    await test_session.refresh(project)
    yield project


@pytest.mark.asyncio
async def test_build_and_send_package(client: AsyncClient, sample_project_complete: Project) -> None:
    # 1. Build package
    build_resp = await client.post(f"/api/v1/projects/{sample_project_complete.id}/package")
    assert build_resp.status_code == 200
    pkg_data = build_resp.json()
    assert pkg_data["status"] == "ready"
    package_id = pkg_data["id"]

    # 2. Get package by ID
    get_resp = await client.get(f"/api/v1/packages/{package_id}")
    assert get_resp.status_code == 200
    assert get_resp.json()["id"] == package_id

    # 3. Send package
    send_resp = await client.post(f"/api/v1/packages/{package_id}/send")
    assert send_resp.status_code == 200
    send_job = send_resp.json()
    assert send_job["kind"] == "send"
    assert send_job["status"] in ("queued", "running", "succeeded")


@pytest.mark.asyncio
async def test_build_package_incomplete_fails(client: AsyncClient, test_session: AsyncSession) -> None:
    project = Project(
        id="proj-incomplete-pkg",
        workspace_id="00000000-0000-0000-0000-000000000001",
        name="Incomplete Package Project",
        status="draft",
    )
    test_session.add(project)
    await test_session.commit()

    resp = await client.post(f"/api/v1/projects/{project.id}/package")
    assert resp.status_code == 400
    assert resp.json()["code"] == "INCOMPLETE_PROJECT"
