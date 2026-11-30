from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.exceptions import NotFoundError
from app.models import SavedRecipient
from app.models.base import generate_uuid
from app.schemas.recipient import RecipientInput


class RecipientService:
    @staticmethod
    async def list_saved_recipients(
        session: AsyncSession,
        workspace_id: str,
    ) -> list[SavedRecipient]:
        stmt = (
            select(SavedRecipient)
            .where(SavedRecipient.workspace_id == workspace_id)
            .order_by(SavedRecipient.name.asc())
        )
        result = await session.execute(stmt)
        return list(result.scalars().all())

    @staticmethod
    async def save_recipient(
        session: AsyncSession,
        workspace_id: str,
        input_data: RecipientInput,
    ) -> SavedRecipient:
        # Check if recipient exists by email in this workspace
        existing = (
            await session.execute(
                select(SavedRecipient).where(
                    SavedRecipient.workspace_id == workspace_id,
                    SavedRecipient.email == input_data.email.strip().lower(),
                )
            )
        ).scalar_one_or_none()

        if existing:
            existing.name = input_data.name.strip()
            existing.role = input_data.role.strip()
            existing.company = input_data.company.strip()
            existing.industry = input_data.industry.strip() if input_data.industry else None
            existing.business_priorities = input_data.business_priorities
            existing.personalisation = input_data.personalisation
            saved = existing
        else:
            saved = SavedRecipient(
                id=f"rcp_{generate_uuid()[:8]}",
                workspace_id=workspace_id,
                name=input_data.name.strip(),
                role=input_data.role.strip(),
                company=input_data.company.strip(),
                email=input_data.email.strip().lower(),
                industry=input_data.industry.strip() if input_data.industry else None,
                business_priorities=input_data.business_priorities,
                personalisation=input_data.personalisation,
            )
            session.add(saved)

        await session.commit()
        await session.refresh(saved)
        return saved

    @staticmethod
    async def delete_recipient(
        session: AsyncSession,
        workspace_id: str,
        recipient_id: str,
    ) -> None:
        # Hard delete per specs/008 §3.4
        existing = (
            await session.execute(
                select(SavedRecipient).where(
                    SavedRecipient.workspace_id == workspace_id,
                    SavedRecipient.id == recipient_id,
                )
            )
        ).scalar_one_or_none()

        if not existing:
            raise NotFoundError("Recipient", recipient_id)

        await session.delete(existing)
        await session.commit()
