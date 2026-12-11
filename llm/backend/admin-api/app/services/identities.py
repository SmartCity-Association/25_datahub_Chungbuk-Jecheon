from __future__ import annotations

from uuid import UUID

from fastapi import HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.repositories.identities import IdentityRepository


class IdentityService:
    def __init__(self, repository: IdentityRepository | None = None) -> None:
        self.repository = repository or IdentityRepository()

    async def list_organizations(self, db: AsyncSession) -> list[dict]:
        return await self.repository.list_organizations(db)

    async def list_users(
        self,
        db: AsyncSession,
        *,
        q: str | None = None,
        organization_code: str | None = None,
        status: str | None = None,
        page: int = 1,
        page_size: int = 20,
    ) -> tuple[list[dict], int]:
        return await self.repository.list_users(
            db,
            q=q,
            organization_code=organization_code,
            status=status,
            page=page,
            page_size=page_size,
        )

    async def pre_register_user(self, db: AsyncSession, data: dict) -> dict:
        self._validate_memberships(data.get("memberships") or [])
        return await self.repository.upsert_user(db, data)

    async def update_user_status(self, db: AsyncSession, user_id: UUID, status_value: str) -> dict:
        user = await self.repository.update_user_status(db, user_id=user_id, status=status_value)
        if user is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Identity user not found")
        return user

    def _validate_memberships(self, memberships: list[dict]) -> None:
        seen = set()
        for membership in memberships:
            organization_code = membership.get("organization_code")
            if organization_code in seen:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail=f"Duplicate organization membership: {organization_code}",
                )
            seen.add(organization_code)


identity_service = IdentityService()
