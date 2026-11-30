import pytest
from app.database import Base
from app.models import (
    Package,
    Preset,
    Project,
    SavedRecipient,
    UsageRecord,
    Workspace,
    WorkspaceSettings,
)
from scripts.seed import (
    CORE_PROJECTS,
    DEFAULT_WORKSPACE_ID,
    SEED_PRESETS,
    SEED_RECIPIENTS,
    SEND_HISTORY,
    parse_iso,
)
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine


@pytest.mark.asyncio
async def test_seed_execution() -> None:
    test_engine = create_async_engine("sqlite+aiosqlite:///:memory:", echo=False)
    async_session = async_sessionmaker(bind=test_engine, class_=AsyncSession, expire_on_commit=False)

    async with test_engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    async with async_session() as session:
        # Run seed logic
        ws = Workspace(id=DEFAULT_WORKSPACE_ID, name="Default Workspace")
        session.add(ws)

        session.add(WorkspaceSettings(workspace_id=DEFAULT_WORKSPACE_ID))

        session.add(
            UsageRecord(
                id="usg_seed",
                workspace_id=DEFAULT_WORKSPACE_ID,
                period_start=parse_iso("2026-09-01T00:00:00.000Z"),
                period_end=parse_iso("2026-09-30T23:59:59.000Z"),
                videos_generated=186,
                video_quota=250,
                emails_sent=142,
                email_quota=500,
                spend_minor_units=24180,
                currency="GBP",
            )
        )

        for rcp in SEED_RECIPIENTS:
            session.add(
                SavedRecipient(
                    id=rcp["id"],
                    workspace_id=DEFAULT_WORKSPACE_ID,
                    name=rcp["name"],
                    role=rcp["role"],
                    company=rcp["company"],
                    email=rcp["email"],
                    industry=rcp.get("industry"),
                    business_priorities=rcp.get("businessPriorities", []),
                    personalisation=rcp.get("personalisation", "medium"),
                )
            )

        for p in SEED_PRESETS:
            session.add(
                Preset(
                    id=p["id"],
                    workspace_id=DEFAULT_WORKSPACE_ID,
                    kind=p["kind"],
                    name=p["name"],
                    description=p.get("description"),
                    is_default=p["isDefault"],
                    config=p.get("config", {}),
                )
            )

        all_projects = CORE_PROJECTS + SEND_HISTORY
        for prj_data in all_projects:
            prj = Project(
                id=prj_data["id"],
                workspace_id=DEFAULT_WORKSPACE_ID,
                name=prj_data["name"],
                status=prj_data["status"],
                created_at=prj_data["created_at"],
                updated_at=prj_data["updated_at"],
            )
            session.add(prj)
            await session.flush()

            if prj_data.get("package"):
                pkg_dict = prj_data["package"]
                session.add(
                    Package(
                        id=pkg_dict["id"],
                        project_id=prj.id,
                        recipient_snapshot=pkg_dict["recipient"],
                        email_snapshot=pkg_dict["email"],
                        video_snapshot=pkg_dict["video"],
                        report_snapshot=pkg_dict["reportAttachment"],
                        approved_at=parse_iso(pkg_dict["approvedAt"])
                        if pkg_dict.get("approvedAt")
                        else None,
                        approved_by=pkg_dict.get("approvedBy"),
                        sent_at=parse_iso(pkg_dict["sentAt"])
                        if pkg_dict.get("sentAt")
                        else None,
                        status=pkg_dict["status"],
                    )
                )

        await session.commit()

    # Query back and verify counts match exactly
    async with async_session() as session:
        projects_count = (await session.execute(select(Project))).scalars().all()
        presets_count = (await session.execute(select(Preset))).scalars().all()
        recipients_count = (await session.execute(select(SavedRecipient))).scalars().all()
        packages_count = (await session.execute(select(Package))).scalars().all()

        assert len(projects_count) == 17  # 7 core + 10 history
        assert len(presets_count) == 12
        assert len(recipients_count) == 6
        assert len(packages_count) == 13  # 3 core + 10 history

    await test_engine.dispose()
