from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.settings import (
    WorkspaceSettings,
    default_retention,
    default_tracking,
)
from app.schemas.settings import (
    RetentionSettingsSchema,
    TrackingSettingsSchema,
    WorkspaceSettingsPatch,
    WorkspaceSettingsSchema,
)


class SettingsService:
    @staticmethod
    def _to_schema(settings: WorkspaceSettings) -> WorkspaceSettingsSchema:
        tracking_data = settings.tracking or default_tracking()
        retention_data = settings.retention or default_retention()

        return WorkspaceSettingsSchema(
            tracking=TrackingSettingsSchema(
                opens=bool(tracking_data.get("opens", False)),
                clicks=bool(tracking_data.get("clicks", False)),
                disclose_to_recipient=bool(tracking_data.get("discloseToRecipient", False)),
            ),
            retention=RetentionSettingsSchema(
                report_days=int(retention_data.get("reportDays", 0)),
                package_days=int(retention_data.get("packageDays", 0)),
                purge_recipient_with_project=bool(
                    retention_data.get("purgeRecipientWithProject", False)
                ),
            ),
        )

    @staticmethod
    async def get_settings(
        db: AsyncSession,
        workspace_id: str,
    ) -> WorkspaceSettingsSchema:
        stmt = select(WorkspaceSettings).where(WorkspaceSettings.workspace_id == workspace_id)
        res = await db.execute(stmt)
        record = res.scalar_one_or_none()

        if not record:
            # Auto-upsert with all-false defaults on first access
            record = WorkspaceSettings(
                workspace_id=workspace_id,
                tracking=default_tracking(),
                retention=default_retention(),
            )
            db.add(record)
            await db.commit()
            await db.refresh(record)

        return SettingsService._to_schema(record)

    @staticmethod
    async def update_settings(
        db: AsyncSession,
        workspace_id: str,
        patch: WorkspaceSettingsPatch,
    ) -> WorkspaceSettingsSchema:
        stmt = select(WorkspaceSettings).where(WorkspaceSettings.workspace_id == workspace_id)
        res = await db.execute(stmt)
        record = res.scalar_one_or_none()

        if not record:
            record = WorkspaceSettings(
                workspace_id=workspace_id,
                tracking=default_tracking(),
                retention=default_retention(),
            )
            db.add(record)

        # Shallow merge tracking
        if patch.tracking is not None:
            current_tracking = dict(record.tracking or default_tracking())
            if patch.tracking.opens is not None:
                current_tracking["opens"] = patch.tracking.opens
            if patch.tracking.clicks is not None:
                current_tracking["clicks"] = patch.tracking.clicks
            if patch.tracking.disclose_to_recipient is not None:
                current_tracking["discloseToRecipient"] = patch.tracking.disclose_to_recipient
            record.tracking = current_tracking

        # Shallow merge retention
        if patch.retention is not None:
            current_retention = dict(record.retention or default_retention())
            if patch.retention.report_days is not None:
                current_retention["reportDays"] = patch.retention.report_days
            if patch.retention.package_days is not None:
                current_retention["packageDays"] = patch.retention.package_days
            if patch.retention.purge_recipient_with_project is not None:
                current_retention["purgeRecipientWithProject"] = patch.retention.purge_recipient_with_project
            record.retention = current_retention

        await db.commit()
        await db.refresh(record)

        return SettingsService._to_schema(record)

