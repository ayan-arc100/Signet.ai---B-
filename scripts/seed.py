"""Seed script mirroring lib/api/mock/fixtures.ts.

Populates default workspace, settings, usage, presets, saved recipients,
and seed projects with full history.
"""

import asyncio
from datetime import UTC, datetime
from typing import Any

from app.database import async_session_factory
from app.models import (
    Package,
    Preset,
    Project,
    SavedRecipient,
    UsageRecord,
    Workspace,
    WorkspaceSettings,
)
from sqlalchemy import delete, select

DEFAULT_WORKSPACE_ID = "00000000-0000-0000-0000-000000000001"


def parse_iso(dt_str: str) -> datetime:
    return datetime.fromisoformat(dt_str)


NORTHGATE_CONTACT: dict[str, Any] = {
    "id": "rcp_northgate",
    "name": "Priya Raghunathan",
    "role": "Head of Reward",
    "company": "Northgate",
    "email": "p.raghunathan@northgate.example",
    "industry": "Manufacturing",
    "businessPriorities": ["cost control", "retention"],
    "personalisation": "high",
}

ORRIN_CONTACT: dict[str, Any] = {
    "id": "rcp_orrin",
    "name": "Daniel Okonjo",
    "role": "Portfolio Director",
    "company": "Orrin Wealth",
    "email": "d.okonjo@orrinwealth.example",
    "industry": "Wealth management",
    "businessPriorities": ["income stability"],
    "personalisation": "medium",
}

PEMBERTON_CONTACT: dict[str, Any] = {
    "id": "rcp_pemberton",
    "name": "Marguerite Dallow",
    "role": "Operations Lead",
    "company": "Pemberton",
    "email": "m.dallow@pemberton.example",
    "industry": "Private banking",
    "businessPriorities": ["continuity of service"],
    "personalisation": "low",
}

HALLOWAY_CONTACT: dict[str, Any] = {
    "id": "rcp_halloway",
    "name": "Eleanor Vance",
    "role": "Trustee",
    "company": "Halloway Trust",
    "email": "e.vance@hallowaytrust.example",
    "industry": "Charitable trusts",
    "businessPriorities": ["capital preservation"],
    "personalisation": "high",
}

ARDENT_CONTACT: dict[str, Any] = {
    "id": "rcp_ardent",
    "name": "Tobias Renn",
    "role": "Scheme Secretary",
    "company": "Ardent",
    "email": "t.renn@ardent.example",
    "industry": "Pensions",
    "businessPriorities": ["governance", "member outcomes"],
    "personalisation": "medium",
}

BRIGHTMERE_CONTACT: dict[str, Any] = {
    "id": "rcp_brightmere",
    "name": "Saoirse Mullan",
    "role": "Finance Director",
    "company": "Brightmere",
    "email": "s.mullan@brightmere.example",
    "industry": "Professional services",
    "businessPriorities": ["cash flow"],
    "personalisation": "low",
}

SEED_RECIPIENTS: list[dict[str, Any]] = [
    NORTHGATE_CONTACT,
    ORRIN_CONTACT,
    PEMBERTON_CONTACT,
    HALLOWAY_CONTACT,
    ARDENT_CONTACT,
    BRIGHTMERE_CONTACT,
]

SEED_PRESETS: list[dict[str, Any]] = [
    {"id": "avt_default", "kind": "avatar", "name": "Priya — Executive", "description": "Neutral studio background, seated.", "isDefault": True, "config": {}},
    {"id": "avt_warm", "kind": "avatar", "name": "Daniel — Approachable", "description": "Softer framing, standing.", "isDefault": False, "config": {}},
    {"id": "voi_default", "kind": "voice", "name": "Priya Voice", "description": "Measured, mid-register.", "isDefault": True, "config": {}},
    {"id": "voi_warm", "kind": "voice", "name": "Daniel Voice", "description": "Warmer, slightly faster.", "isDefault": False, "config": {}},
    {"id": "sty_executive", "kind": "scriptStyle", "name": "Executive", "description": "Short sentences, no preamble.", "isDefault": True, "config": {}},
    {"id": "sty_explanatory", "kind": "scriptStyle", "name": "Explanatory", "description": "Defines terms as it goes.", "isDefault": False, "config": {}},
    {"id": "vt_standard", "kind": "videoTemplate", "name": "Standard", "description": "Avatar left, captions bottom.", "isDefault": True, "config": {}},
    {"id": "brand_default", "kind": "branding", "name": "House brand", "description": "Applied automatically; not chosen per video.", "isDefault": True, "config": {}},
    {"id": "cta_book_meeting", "kind": "cta", "name": "Book a Meeting", "description": "Opens the scheduling page.", "isDefault": True, "config": {}},
    {"id": "cta_reply", "kind": "cta", "name": "Reply to this email", "description": "No link; invites a direct reply.", "isDefault": False, "config": {}},
    {"id": "sig_default", "kind": "signature", "name": "Standard signature", "description": None, "isDefault": True, "config": {}},
    {"id": "seg_all", "kind": "segment", "name": "All clients", "description": None, "isDefault": True, "config": {}},
]


def make_package_data(
    pkg_id: str,
    project_id: str,
    status: str,
    contact: dict[str, Any],
    subject: str,
    body: str,
    report_file_name: str,
    report_size_bytes: int,
    approved_at: str,
    sent_at: str,
    duration_sec: int,
) -> dict[str, Any]:
    return {
        "id": pkg_id,
        "projectId": project_id,
        "recipient": contact,
        "email": {
            "id": f"eml_{project_id[4:]}",
            "projectId": project_id,
            "subject": subject,
            "greeting": f"Hello {contact['name'].split()[0]},",
            "body": body,
            "ctaId": "cta_book_meeting",
            "signatureId": "sig_default",
            "editedByUser": True,
        },
        "video": {
            "id": f"vid_{project_id[4:]}",
            "projectId": project_id,
            "jobId": f"job_{project_id[4:]}",
            "avatarId": "avt_default",
            "voiceId": "voi_default",
            "format": "landscape",
            "captions": True,
            "durationSec": duration_sec,
        },
        "reportAttachment": {
            "id": f"rpt_{project_id[4:]}",
            "fileName": report_file_name,
            "fileType": "pdf",
            "sizeBytes": report_size_bytes,
            "uploadedAt": approved_at,
            "status": "parsed",
        },
        "approvedAt": approved_at,
        "approvedBy": "Alex Warrender",
        "sentAt": sent_at,
        "status": status,
    }


def make_shipped_project(
    n: int,
    name: str,
    contact: dict[str, Any],
    subject: str,
    sent_at_str: str,
    hours_to_send: int,
    failed: bool = False,
) -> dict[str, Any]:
    project_id = f"prj_h{str(n).zfill(2)}"
    pkg_id = f"pkg_h{str(n).zfill(2)}"
    sent_dt = parse_iso(sent_at_str)
    created_dt = datetime.fromtimestamp(
        sent_dt.timestamp() - hours_to_send * 3600, tz=UTC
    )
    approved_dt = datetime.fromtimestamp(
        sent_dt.timestamp() - 8 * 60, tz=UTC
    )

    approved_at_str = approved_dt.isoformat()

    pkg_data = make_package_data(
        pkg_id=pkg_id,
        project_id=project_id,
        status="failed" if failed else "sent",
        contact=contact,
        subject=subject,
        body="A short walkthrough of what changed, and what it means for you. The full report is attached.",
        report_file_name=f"{project_id}-report.pdf",
        report_size_bytes=600_000 + n * 37_000,
        approved_at=approved_at_str,
        sent_at=sent_at_str,
        duration_sec=110 + n * 7,
    )

    return {
        "id": project_id,
        "name": name,
        "status": "failed" if failed else "sent",
        "created_at": created_dt,
        "updated_at": sent_dt,
        "package": pkg_data,
    }


SEND_HISTORY: list[dict[str, Any]] = [
    make_shipped_project(1, "Interim Valuation — Halloway Trust", HALLOWAY_CONTACT, "Your interim valuation, walked through", "2026-06-12T10:05:00.000Z", 26),
    make_shipped_project(2, "Scheme Governance Update — Ardent", ARDENT_CONTACT, "Three governance changes worth two minutes", "2026-06-25T14:40:00.000Z", 51),
    make_shipped_project(3, "Portfolio Drift Review — Halloway Trust", HALLOWAY_CONTACT, "Where the portfolio drifted this quarter", "2026-07-08T09:15:00.000Z", 19),
    make_shipped_project(4, "Contribution Analysis — Brightmere", BRIGHTMERE_CONTACT, "What drove returns this period", "2026-07-21T16:02:00.000Z", 73),
    make_shipped_project(5, "Annual Statement Walkthrough — Ardent", ARDENT_CONTACT, "Your annual statement, in plain terms", "2026-07-30T11:28:00.000Z", 34),
    make_shipped_project(6, "Liquidity Position — Brightmere", BRIGHTMERE_CONTACT, "A short note on liquidity", "2026-08-06T13:55:00.000Z", 12),
    make_shipped_project(7, "Fee Schedule Change — Halloway Trust", HALLOWAY_CONTACT, "What is changing on your fee schedule", "2026-08-14T08:47:00.000Z", 44),
    make_shipped_project(8, "Rebalancing Summary — Ardent", ARDENT_CONTACT, "This month's rebalancing, explained", "2026-08-27T15:10:00.000Z", 22),
    make_shipped_project(9, "Mandate Review — Brightmere", BRIGHTMERE_CONTACT, "Your mandate review is ready", "2026-08-31T10:33:00.000Z", 61),
    make_shipped_project(10, "Quarterly Commentary — Halloway Trust", HALLOWAY_CONTACT, "Quarterly commentary, recorded for you", "2026-09-01T09:20:00.000Z", 17),
]

CORE_PROJECTS: list[dict[str, Any]] = [
    {
        "id": "prj_8f2a1c",
        "name": "Q3 Portfolio Review — Meridian Capital",
        "status": "ready_for_review",
        "created_at": parse_iso("2026-08-28T09:12:00.000Z"),
        "updated_at": parse_iso("2026-08-29T14:03:00.000Z"),
        "package": None,
    },
    {
        "id": "prj_3d7b90",
        "name": "Annual Performance Report — Halden Group",
        "status": "video_pending",
        "created_at": parse_iso("2026-08-29T11:40:00.000Z"),
        "updated_at": parse_iso("2026-08-29T11:58:00.000Z"),
        "package": None,
    },
    {
        "id": "prj_c14e6b",
        "name": "Benefits Renewal Summary — Northgate",
        "status": "sent",
        "created_at": parse_iso("2026-08-21T08:05:00.000Z"),
        "updated_at": parse_iso("2026-08-22T16:20:00.000Z"),
        "package": make_package_data(
            pkg_id="pkg_4c81de",
            project_id="prj_c14e6b",
            status="sent",
            contact=NORTHGATE_CONTACT,
            subject="Your benefits renewal, in three minutes",
            body="I have pulled the renewal summary apart and recorded a short walkthrough of the three numbers that moved. The full report is attached if you would rather read it.",
            report_file_name="northgate-benefits-renewal-2026.pdf",
            report_size_bytes=1_248_000,
            approved_at="2026-08-22T16:12:00.000Z",
            sent_at="2026-08-22T16:20:00.000Z",
            duration_sec=168,
        ),
    },
    {
        "id": "prj_5a90f2",
        "name": "Risk Exposure Briefing — Calder & Vale",
        "status": "analysing",
        "created_at": parse_iso("2026-08-30T07:22:00.000Z"),
        "updated_at": parse_iso("2026-08-30T07:24:00.000Z"),
        "package": None,
    },
    {
        "id": "prj_71bd48",
        "name": "Fund Factsheet Commentary — Orrin Wealth",
        "status": "sent",
        "created_at": parse_iso("2026-08-27T13:10:00.000Z"),
        "updated_at": parse_iso("2026-08-28T09:47:00.000Z"),
        "package": make_package_data(
            pkg_id="pkg_9f30ab",
            project_id="prj_71bd48",
            status="sent",
            contact=ORRIN_CONTACT,
            subject="What changed in the fund this quarter",
            body="The factsheet reads the same as last quarter until you reach the allocation table. I have recorded a walkthrough of what moved and why it should not worry you.",
            report_file_name="orrin-fund-factsheet-q3.pdf",
            report_size_bytes=862_000,
            approved_at="2026-08-28T09:41:00.000Z",
            sent_at="2026-08-28T09:47:00.000Z",
            duration_sec=132,
        ),
    },
    {
        "id": "prj_e2c507",
        "name": "Client Onboarding Pack — Trellis Partners",
        "status": "draft",
        "created_at": parse_iso("2026-08-31T15:31:00.000Z"),
        "updated_at": parse_iso("2026-08-31T15:31:00.000Z"),
        "package": None,
    },
    {
        "id": "prj_9ab3d1",
        "name": "Custody Migration Notice — Pemberton",
        "status": "failed",
        "created_at": parse_iso("2026-08-26T10:02:00.000Z"),
        "updated_at": parse_iso("2026-08-26T10:19:00.000Z"),
        "package": make_package_data(
            pkg_id="pkg_2b57c9",
            project_id="prj_9ab3d1",
            status="failed",
            contact=PEMBERTON_CONTACT,
            subject="Your custody migration — what happens next",
            body="Nothing needs doing at your end. I have recorded a two-minute explanation of the migration dates and what you will see change.",
            report_file_name="pemberton-custody-migration.pdf",
            report_size_bytes=604_000,
            approved_at="2026-08-26T10:14:00.000Z",
            sent_at="2026-08-26T10:19:00.000Z",
            duration_sec=121,
        ),
    },
]


async def seed() -> None:
    async with async_session_factory() as session:
        # 1. Ensure default workspace
        workspace = (
            await session.execute(
                select(Workspace).where(Workspace.id == DEFAULT_WORKSPACE_ID)
            )
        ).scalar_one_or_none()

        if not workspace:
            workspace = Workspace(
                id=DEFAULT_WORKSPACE_ID,
                name="Default Workspace",
            )
            session.add(workspace)
            await session.flush()

        # 2. Workspace settings
        settings_row = (
            await session.execute(
                select(WorkspaceSettings).where(
                    WorkspaceSettings.workspace_id == DEFAULT_WORKSPACE_ID
                )
            )
        ).scalar_one_or_none()

        if not settings_row:
            session.add(WorkspaceSettings(workspace_id=DEFAULT_WORKSPACE_ID))

        # 3. Usage record
        await session.execute(
            delete(UsageRecord).where(
                UsageRecord.workspace_id == DEFAULT_WORKSPACE_ID
            )
        )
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

        # 4. Saved recipients
        for rcp in SEED_RECIPIENTS:
            existing_rcp = (
                await session.execute(
                    select(SavedRecipient).where(SavedRecipient.id == rcp["id"])
                )
            ).scalar_one_or_none()
            if not existing_rcp:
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

        # 5. Presets
        for p in SEED_PRESETS:
            existing_preset = (
                await session.execute(
                    select(Preset).where(Preset.id == p["id"])
                )
            ).scalar_one_or_none()
            if not existing_preset:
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

        # 6. Projects & Packages
        all_projects = CORE_PROJECTS + SEND_HISTORY
        for prj_data in all_projects:
            existing_prj = (
                await session.execute(
                    select(Project).where(Project.id == prj_data["id"])
                )
            ).scalar_one_or_none()

            if not existing_prj:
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
                    pkg_dict: dict[str, Any] = prj_data["package"]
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
        print("Database seeded successfully with fixtures matching mock data!")


if __name__ == "__main__":
    asyncio.run(seed())
