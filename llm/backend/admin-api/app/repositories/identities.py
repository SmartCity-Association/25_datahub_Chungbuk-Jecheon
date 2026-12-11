from __future__ import annotations

import json
from dataclasses import dataclass
from typing import Any
from uuid import UUID

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession


@dataclass(frozen=True)
class IdentityRecord:
    id: str
    external_idp: str
    external_subject: str
    username: str | None
    email: str | None
    display_name: str | None
    user_type: str
    status: str
    is_superadmin: bool
    organization_codes: tuple[str, ...]
    organization_roles: tuple[str, ...]


class IdentityRepository:
    async def list_organizations(self, db: AsyncSession) -> list[dict]:
        result = await db.execute(
            text(
                """
                SELECT
                    id,
                    code,
                    name,
                    organization_type,
                    status,
                    metadata,
                    created_at,
                    updated_at
                FROM admin.organizations
                ORDER BY
                    CASE code
                        WHEN 'chungbuk' THEN 1
                        WHEN 'jecheon' THEN 2
                        WHEN 'common' THEN 3
                        ELSE 10
                    END,
                    name
                """
            )
        )
        return [dict(row) for row in result.mappings().all()]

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
        params = {
            "q": q,
            "q_like": f"%{q}%" if q else None,
            "organization_code": organization_code,
            "status": status,
            "limit": max(1, min(page_size, 100)),
            "offset": (max(page, 1) - 1) * max(1, min(page_size, 100)),
        }
        rows_result = await db.execute(
            text(
                """
                SELECT
                    u.id,
                    u.external_idp,
                    u.external_subject,
                    u.username,
                    u.email,
                    u.display_name,
                    u.user_type,
                    u.status,
                    u.is_superadmin,
                    u.metadata,
                    u.last_login_at,
                    u.created_at,
                    u.updated_at,
                    COALESCE(
                        jsonb_agg(
                            DISTINCT jsonb_build_object(
                                'organization_id', o.id,
                                'organization_code', o.code,
                                'organization_name', o.name,
                                'role', m.role,
                                'status', m.status
                            )
                        ) FILTER (WHERE m.id IS NOT NULL),
                        '[]'::jsonb
                    ) AS memberships
                FROM admin.users u
                LEFT JOIN admin.org_memberships m ON m.user_id = u.id
                LEFT JOIN admin.organizations o ON o.id = m.organization_id
                WHERE (CAST(:q AS varchar) IS NULL OR u.username ILIKE :q_like OR u.email ILIKE :q_like OR u.display_name ILIKE :q_like)
                  AND (CAST(:status AS varchar) IS NULL OR u.status = CAST(:status AS varchar))
                  AND (
                    CAST(:organization_code AS varchar) IS NULL
                    OR EXISTS (
                        SELECT 1
                        FROM admin.org_memberships m2
                        JOIN admin.organizations o2 ON o2.id = m2.organization_id
                        WHERE m2.user_id = u.id
                          AND m2.status = 'active'
                          AND o2.code = CAST(:organization_code AS varchar)
                    )
                  )
                GROUP BY
                    u.id,
                    u.external_idp,
                    u.external_subject,
                    u.username,
                    u.email,
                    u.display_name,
                    u.user_type,
                    u.status,
                    u.is_superadmin,
                    u.metadata,
                    u.last_login_at,
                    u.created_at,
                    u.updated_at
                ORDER BY u.updated_at DESC, u.created_at DESC
                LIMIT :limit OFFSET :offset
                """
            ),
            params,
        )
        count_result = await db.execute(
            text(
                """
                SELECT COUNT(DISTINCT u.id) AS total
                FROM admin.users u
                WHERE (CAST(:q AS varchar) IS NULL OR u.username ILIKE :q_like OR u.email ILIKE :q_like OR u.display_name ILIKE :q_like)
                  AND (CAST(:status AS varchar) IS NULL OR u.status = CAST(:status AS varchar))
                  AND (
                    CAST(:organization_code AS varchar) IS NULL
                    OR EXISTS (
                        SELECT 1
                        FROM admin.org_memberships m2
                        JOIN admin.organizations o2 ON o2.id = m2.organization_id
                        WHERE m2.user_id = u.id
                          AND m2.status = 'active'
                          AND o2.code = CAST(:organization_code AS varchar)
                    )
                  )
                """
            ),
            params,
        )
        return [dict(row) for row in rows_result.mappings().all()], int(count_result.scalar_one() or 0)

    async def upsert_user(self, db: AsyncSession, data: dict[str, Any]) -> dict:
        result = await db.execute(
            text(
                """
                INSERT INTO admin.users (
                    external_idp,
                    external_subject,
                    username,
                    email,
                    display_name,
                    user_type,
                    status,
                    is_superadmin,
                    metadata
                ) VALUES (
                    :external_idp,
                    :external_subject,
                    :username,
                    :email,
                    :display_name,
                    :user_type,
                    :status,
                    :is_superadmin,
                    CAST(:metadata AS JSONB)
                )
                ON CONFLICT (external_idp, external_subject) DO UPDATE SET
                    username = EXCLUDED.username,
                    email = EXCLUDED.email,
                    display_name = EXCLUDED.display_name,
                    user_type = EXCLUDED.user_type,
                    status = EXCLUDED.status,
                    is_superadmin = EXCLUDED.is_superadmin,
                    metadata = EXCLUDED.metadata,
                    updated_at = NOW()
                RETURNING
                    id,
                    external_idp,
                    external_subject,
                    username,
                    email,
                    display_name,
                    user_type,
                    status,
                    is_superadmin,
                    metadata,
                    last_login_at,
                    created_at,
                    updated_at
                """
            ),
            {
                **data,
                "metadata": json.dumps(data.get("metadata") or {}, ensure_ascii=False),
            },
        )
        user = dict(result.mappings().one())
        await self.replace_memberships(db, user_id=user["id"], memberships=data.get("memberships") or [])
        return await self.get_user_by_id(db, user["id"]) or {**user, "memberships": []}

    async def get_user_by_id(self, db: AsyncSession, user_id: UUID) -> dict | None:
        users, _ = await self.list_users_by_ids(db, [user_id])
        return users[0] if users else None

    async def list_users_by_ids(self, db: AsyncSession, user_ids: list[UUID]) -> tuple[list[dict], int]:
        if not user_ids:
            return [], 0
        result = await db.execute(
            text(
                """
                SELECT
                    u.id,
                    u.external_idp,
                    u.external_subject,
                    u.username,
                    u.email,
                    u.display_name,
                    u.user_type,
                    u.status,
                    u.is_superadmin,
                    u.metadata,
                    u.last_login_at,
                    u.created_at,
                    u.updated_at,
                    COALESCE(
                        jsonb_agg(
                            DISTINCT jsonb_build_object(
                                'organization_id', o.id,
                                'organization_code', o.code,
                                'organization_name', o.name,
                                'role', m.role,
                                'status', m.status
                            )
                        ) FILTER (WHERE m.id IS NOT NULL),
                        '[]'::jsonb
                    ) AS memberships
                FROM admin.users u
                LEFT JOIN admin.org_memberships m ON m.user_id = u.id
                LEFT JOIN admin.organizations o ON o.id = m.organization_id
                WHERE u.id = ANY(:user_ids)
                GROUP BY
                    u.id,
                    u.external_idp,
                    u.external_subject,
                    u.username,
                    u.email,
                    u.display_name,
                    u.user_type,
                    u.status,
                    u.is_superadmin,
                    u.metadata,
                    u.last_login_at,
                    u.created_at,
                    u.updated_at
                """
            ),
            {"user_ids": user_ids},
        )
        rows = [dict(row) for row in result.mappings().all()]
        return rows, len(rows)

    async def replace_memberships(
        self,
        db: AsyncSession,
        *,
        user_id: UUID,
        memberships: list[dict[str, Any]],
    ) -> None:
        await db.execute(
            text("UPDATE admin.org_memberships SET status = 'disabled', updated_at = NOW() WHERE user_id = :user_id"),
            {"user_id": user_id},
        )
        for membership in memberships:
            await db.execute(
                text(
                    """
                    INSERT INTO admin.org_memberships (user_id, organization_id, role, status)
                    SELECT :user_id, o.id, :role, 'active'
                    FROM admin.organizations o
                    WHERE o.code = :organization_code
                    ON CONFLICT (user_id, organization_id) DO UPDATE SET
                        role = EXCLUDED.role,
                        status = 'active',
                        updated_at = NOW()
                    """
                ),
                {
                    "user_id": user_id,
                    "organization_code": membership["organization_code"],
                    "role": membership["role"],
                },
            )

    async def update_user_status(self, db: AsyncSession, *, user_id: UUID, status: str) -> dict | None:
        await db.execute(
            text(
                """
                UPDATE admin.users
                SET status = :status, updated_at = NOW()
                WHERE id = :user_id
                """
            ),
            {"user_id": user_id, "status": status},
        )
        return await self.get_user_by_id(db, user_id)

    async def get_user_by_external_identity(
        self,
        db: AsyncSession,
        *,
        external_idp: str,
        external_subject: str,
    ) -> IdentityRecord | None:
        result = await db.execute(
            text(
                """
                SELECT
                    u.id,
                    u.external_idp,
                    u.external_subject,
                    u.username,
                    u.email,
                    u.display_name,
                    u.user_type,
                    u.status,
                    u.is_superadmin,
                    COALESCE(
                        array_remove(array_agg(DISTINCT o.code), NULL),
                        ARRAY[]::varchar[]
                    ) AS organization_codes,
                    COALESCE(
                        array_remove(array_agg(DISTINCT m.role), NULL),
                        ARRAY[]::varchar[]
                    ) AS organization_roles
                FROM admin.users u
                LEFT JOIN admin.org_memberships m
                  ON m.user_id = u.id
                 AND m.status = 'active'
                LEFT JOIN admin.organizations o
                  ON o.id = m.organization_id
                 AND o.status = 'active'
                WHERE u.external_idp = :external_idp
                  AND u.external_subject = :external_subject
                GROUP BY
                    u.id,
                    u.external_idp,
                    u.external_subject,
                    u.username,
                    u.email,
                    u.display_name,
                    u.user_type,
                    u.status,
                    u.is_superadmin
                """
            ),
            {"external_idp": external_idp, "external_subject": external_subject},
        )
        row = result.mappings().first()
        return self._to_record(dict(row)) if row else None

    async def sync_user_from_verified_identity(
        self,
        db: AsyncSession,
        *,
        external_idp: str,
        external_subject: str,
        username: str | None,
    ) -> IdentityRecord | None:
        """Keep the display/history ID aligned with the verified SSO identity.

        ``is_superadmin`` remains in the legacy table for compatibility, but it
        is explicitly cleared because authorization is derived from the SSO identity.
        """

        await db.execute(
            text(
                """
                UPDATE admin.users
                SET username = COALESCE(:username, username),
                    is_superadmin = FALSE,
                    last_login_at = NOW(),
                    updated_at = NOW()
                WHERE external_idp = :external_idp
                  AND external_subject = :external_subject
                """
            ),
            {
                "external_idp": external_idp,
                "external_subject": external_subject,
                "username": username,
            },
        )
        return await self.get_user_by_external_identity(
            db,
            external_idp=external_idp,
            external_subject=external_subject,
        )

    async def create_user_from_claims(
        self,
        db: AsyncSession,
        *,
        external_idp: str,
        external_subject: str,
        username: str | None,
        email: str | None,
        display_name: str | None,
        user_type: str,
        is_superadmin: bool,
        organization_codes: tuple[str, ...],
        role: str,
        metadata: dict[str, Any] | None = None,
    ) -> IdentityRecord:
        await db.execute(
            text(
                """
                INSERT INTO admin.users (
                    external_idp,
                    external_subject,
                    username,
                    email,
                    display_name,
                    user_type,
                    is_superadmin,
                    metadata,
                    last_login_at
                ) VALUES (
                    :external_idp,
                    :external_subject,
                    :username,
                    :email,
                    :display_name,
                    :user_type,
                    :is_superadmin,
                    CAST(:metadata AS JSONB),
                    NOW()
                )
                ON CONFLICT (external_idp, external_subject) DO UPDATE SET
                    username = EXCLUDED.username,
                    email = EXCLUDED.email,
                    display_name = EXCLUDED.display_name,
                    last_login_at = NOW(),
                    updated_at = NOW()
                """
            ),
            {
                "external_idp": external_idp,
                "external_subject": external_subject,
                "username": username,
                "email": email,
                "display_name": display_name,
                "user_type": user_type,
                "is_superadmin": is_superadmin,
                "metadata": json.dumps(metadata or {}, ensure_ascii=False),
            },
        )
        for organization_code in organization_codes:
            await db.execute(
                text(
                    """
                    INSERT INTO admin.org_memberships (user_id, organization_id, role)
                    SELECT u.id, o.id, :role
                    FROM admin.users u
                    JOIN admin.organizations o ON o.code = :organization_code
                    WHERE u.external_idp = :external_idp
                      AND u.external_subject = :external_subject
                    ON CONFLICT (user_id, organization_id) DO UPDATE SET
                        role = EXCLUDED.role,
                        status = 'active',
                        updated_at = NOW()
                    """
                ),
                {
                    "external_idp": external_idp,
                    "external_subject": external_subject,
                    "organization_code": organization_code,
                    "role": role,
                },
            )
        record = await self.get_user_by_external_identity(
            db,
            external_idp=external_idp,
            external_subject=external_subject,
        )
        if record is None:
            raise RuntimeError("Provisioned user could not be loaded")
        return record

    async def touch_last_login(
        self,
        db: AsyncSession,
        *,
        external_idp: str,
        external_subject: str,
    ) -> None:
        await db.execute(
            text(
                """
                UPDATE admin.users
                SET last_login_at = NOW(), updated_at = NOW()
                WHERE external_idp = :external_idp
                  AND external_subject = :external_subject
                """
            ),
            {"external_idp": external_idp, "external_subject": external_subject},
        )

    def _to_record(self, row: dict[str, Any]) -> IdentityRecord:
        return IdentityRecord(
            id=str(row["id"]),
            external_idp=str(row["external_idp"]),
            external_subject=str(row["external_subject"]),
            username=row.get("username"),
            email=row.get("email"),
            display_name=row.get("display_name"),
            user_type=str(row["user_type"]),
            status=str(row["status"]),
            is_superadmin=bool(row["is_superadmin"]),
            organization_codes=tuple(sorted(str(value) for value in row.get("organization_codes") or [])),
            organization_roles=tuple(sorted(str(value) for value in row.get("organization_roles") or [])),
        )
