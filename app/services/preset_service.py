from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.exceptions import ConflictError, NotFoundError
from app.models import Preset
from app.models.base import generate_uuid, utc_now
from app.schemas.preset import CreatePresetInput, PresetInput


class PresetService:
    @staticmethod
    async def list_presets(
        session: AsyncSession,
        workspace_id: str,
        kind: str | None = None,
        include_archived: bool = False,
    ) -> list[Preset]:
        stmt = select(Preset).where(Preset.workspace_id == workspace_id)

        if kind:
            stmt = stmt.where(Preset.kind == kind)

        if not include_archived:
            stmt = stmt.where(Preset.archived_at.is_(None))

        # Order: defaults first, then by name
        stmt = stmt.order_by(Preset.is_default.desc(), Preset.name.asc())
        result = await session.execute(stmt)
        return list(result.scalars().all())

    @staticmethod
    async def create_preset(
        session: AsyncSession,
        workspace_id: str,
        input_data: CreatePresetInput,
    ) -> Preset:
        # Check if this is the first preset of its kind in the workspace
        count_stmt = select(func.count(Preset.id)).where(
            Preset.workspace_id == workspace_id,
            Preset.kind == input_data.kind,
        )
        existing_count = (await session.execute(count_stmt)).scalar() or 0
        is_default = existing_count == 0

        preset = Preset(
            id=f"{input_data.kind[:3]}_{generate_uuid()[:8]}",
            workspace_id=workspace_id,
            kind=input_data.kind,
            name=input_data.name.strip(),
            description=input_data.description.strip() if input_data.description else None,
            is_default=is_default,
            thumbnail_url=input_data.thumbnail_url,
            config=input_data.config,
        )
        session.add(preset)
        await session.commit()
        await session.refresh(preset)
        return preset

    @staticmethod
    async def get_preset(
        session: AsyncSession,
        workspace_id: str,
        preset_id: str,
    ) -> Preset | None:
        return (
            await session.execute(
                select(Preset).where(
                    Preset.workspace_id == workspace_id,
                    Preset.id == preset_id,
                )
            )
        ).scalar_one_or_none()

    @staticmethod
    async def update_preset(
        session: AsyncSession,
        workspace_id: str,
        preset_id: str,
        input_data: PresetInput,
    ) -> Preset:
        preset = (
            await session.execute(
                select(Preset).where(
                    Preset.workspace_id == workspace_id,
                    Preset.id == preset_id,
                )
            )
        ).scalar_one_or_none()

        if not preset:
            raise NotFoundError("Preset", preset_id)

        if input_data.name:
            preset.name = input_data.name.strip()
        if input_data.description is not None:
            preset.description = input_data.description.strip() if input_data.description else None
        if input_data.config is not None:
            preset.config = input_data.config

        await session.commit()
        await session.refresh(preset)
        return preset

    @staticmethod
    async def archive_preset(
        session: AsyncSession,
        workspace_id: str,
        preset_id: str,
    ) -> Preset:
        preset = (
            await session.execute(
                select(Preset).where(
                    Preset.workspace_id == workspace_id,
                    Preset.id == preset_id,
                )
            )
        ).scalar_one_or_none()

        if not preset:
            raise NotFoundError("Preset", preset_id)

        if preset.is_default:
            raise ConflictError("Cannot archive a default preset")

        preset.archived_at = utc_now()
        await session.commit()
        await session.refresh(preset)
        return preset

    @staticmethod
    async def delete_preset(
        session: AsyncSession,
        workspace_id: str,
        preset_id: str,
    ) -> bool:
        preset = (
            await session.execute(
                select(Preset).where(
                    Preset.workspace_id == workspace_id,
                    Preset.id == preset_id,
                )
            )
        ).scalar_one_or_none()

        if not preset:
            raise NotFoundError("Preset", preset_id)

        await session.delete(preset)
        await session.commit()
        return True

    @staticmethod
    async def restore_preset(
        session: AsyncSession,
        workspace_id: str,
        preset_id: str,
    ) -> Preset:
        preset = (
            await session.execute(
                select(Preset).where(
                    Preset.workspace_id == workspace_id,
                    Preset.id == preset_id,
                )
            )
        ).scalar_one_or_none()

        if not preset:
            raise NotFoundError("Preset", preset_id)

        preset.archived_at = None
        await session.commit()
        await session.refresh(preset)
        return preset

    @staticmethod
    async def set_default_preset(
        session: AsyncSession,
        workspace_id: str,
        preset_id: str,
    ) -> Preset:
        preset = (
            await session.execute(
                select(Preset).where(
                    Preset.workspace_id == workspace_id,
                    Preset.id == preset_id,
                )
            )
        ).scalar_one_or_none()

        if not preset:
            raise NotFoundError("Preset", preset_id)

        if preset.archived_at is not None:
            raise ConflictError("Cannot set an archived preset as default")

        # In a single transaction: clear is_default on all presets of the same kind, then set this one
        await session.execute(
            update(Preset)
            .where(Preset.workspace_id == workspace_id, Preset.kind == preset.kind)
            .values(is_default=False)
        )
        preset.is_default = True

        await session.commit()
        await session.refresh(preset)
        return preset
