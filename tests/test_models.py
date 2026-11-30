from datetime import UTC, datetime

import pytest
from app.database import Base
from app.models import (
    Analysis,
    EmailDraft,
    Job,
    Package,
    Preset,
    Project,
    Recipient,
    Report,
    SavedRecipient,
    Script,
    UsageRecord,
    VideoAsset,
    Workspace,
    WorkspaceSettings,
)
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine


@pytest.mark.asyncio
async def test_full_model_hierarchy() -> None:
    # Use SQLite in-memory engine to verify schema and relationships
    test_engine = create_async_engine("sqlite+aiosqlite:///:memory:", echo=False)
    async_session = async_sessionmaker(bind=test_engine, class_=AsyncSession, expire_on_commit=False)

    async with test_engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    async with async_session() as session:
        # 1. Create Workspace
        ws = Workspace(id="ws_test", name="Test Workspace")
        session.add(ws)

        # 2. Create Project
        prj = Project(
            id="prj_test",
            workspace_id="ws_test",
            name="Test Review",
            status="draft",
        )
        session.add(prj)
        await session.flush()

        # 3. Create Report
        report = Report(
            id="rpt_test",
            project_id="prj_test",
            file_name="test.pdf",
            file_type="pdf",
            size_bytes=1024,
            status="parsed",
            excerpt="Executive summary text",
        )
        session.add(report)

        # 4. Create Recipient
        recipient = Recipient(
            id="rcp_test",
            workspace_id="ws_test",
            project_id="prj_test",
            name="Jane Doe",
            role="CFO",
            company="Acme Corp",
            email="jane@example.com",
            business_priorities=["growth", "margin"],
            personalisation="high",
        )
        session.add(recipient)

        # 5. Create Analysis
        analysis = Analysis(
            id="anl_test",
            project_id="prj_test",
            executive_summary="Summary of test",
            key_insights=[{"id": "ins_1", "title": "Growth", "detail": "Strong"}],
            talking_points=[{"id": "tp_1", "order": 1, "text": "Point 1", "included": True}],
        )
        session.add(analysis)

        # 6. Create Script
        script = Script(
            id="scr_test",
            project_id="prj_test",
            body="Welcome to the report.",
            estimated_duration_sec=90,
            style_id="sty_executive",
        )
        session.add(script)

        # 7. Create Video
        video = VideoAsset(
            id="vid_test",
            project_id="prj_test",
            job_id="job_test",
            avatar_id="avt_default",
            voice_id="voi_default",
            format="landscape",
            captions=True,
            duration_sec=90,
        )
        session.add(video)

        # 8. Create EmailDraft
        email = EmailDraft(
            id="eml_test",
            project_id="prj_test",
            subject="Your Q3 Review",
            greeting="Hello Jane,",
            body="Here is your walkthrough video.",
            cta_id="cta_book_meeting",
            signature_id="sig_default",
        )
        session.add(email)

        # 9. Create Package
        pkg = Package(
            id="pkg_test",
            project_id="prj_test",
            recipient_snapshot={"name": "Jane Doe", "email": "jane@example.com"},
            email_snapshot={"subject": "Your Q3 Review"},
            video_snapshot={"format": "landscape"},
            report_snapshot={"fileName": "test.pdf"},
            status="ready",
        )
        session.add(pkg)

        # 10. Presets & Saved Recipients & Jobs & Settings & Usage
        preset = Preset(
            id="pre_test",
            workspace_id="ws_test",
            kind="avatar",
            name="Test Avatar",
            is_default=True,
            config={"previewUrl": "/avatars/test.png"},
        )
        session.add(preset)

        saved_rcp = SavedRecipient(
            id="srcp_test",
            workspace_id="ws_test",
            name="John Smith",
            role="Director",
            company="Beta Corp",
            email="john@example.com",
            business_priorities=["retention"],
        )
        session.add(saved_rcp)

        job = Job(
            id="job_test_1",
            workspace_id="ws_test",
            project_id="prj_test",
            kind="analysis",
            status="running",
            progress=50,
            stage="Analyzing metrics",
        )
        session.add(job)

        settings = WorkspaceSettings(workspace_id="ws_test")
        session.add(settings)

        now = datetime.now(UTC)
        usage = UsageRecord(
            id="usg_test",
            workspace_id="ws_test",
            period_start=now,
            period_end=now,
            videos_generated=10,
            video_quota=100,
            emails_sent=5,
            email_quota=200,
            spend_minor_units=1500,
        )
        session.add(usage)

        await session.commit()

    # Query back and verify eager loading and fields
    async with async_session() as session:
        queried_prj = (
            await session.execute(
                select(Project).where(Project.id == "prj_test")
            )
        ).scalar_one()

        assert queried_prj.name == "Test Review"
        assert queried_prj.report.file_name == "test.pdf"
        assert queried_prj.recipient.email == "jane@example.com"
        assert len(queried_prj.analysis.key_insights) == 1
        assert queried_prj.script.estimated_duration_sec == 90
        assert queried_prj.video.format == "landscape"
        assert queried_prj.email.subject == "Your Q3 Review"
        assert queried_prj.package.status == "ready"

        queried_settings = (
            await session.execute(
                select(WorkspaceSettings).where(WorkspaceSettings.workspace_id == "ws_test")
            )
        ).scalar_one()
        assert queried_settings.tracking["opens"] is False
        assert queried_settings.tracking["clicks"] is False

    await test_engine.dispose()
