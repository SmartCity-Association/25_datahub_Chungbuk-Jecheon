from __future__ import annotations

from dataclasses import dataclass
from typing import Annotated, Protocol

from fastapi import Depends, HTTPException, status


class RbacUser(Protocol):
    user_id: str
    roles: tuple[str, ...]
    is_superadmin: bool
    organization_codes: tuple[str, ...]


READ_ACTIONS = frozenset({"list", "read", "execute"})
WRITE_ACTIONS = frozenset({"create", "update", "delete", "approve", "enable_disable"})
ORG_ROLES = frozenset({"owner", "admin", "member"})
LEGACY_ROLE_TO_ORG_ROLE = {
    "super_admin": "owner",
    "admin": "admin",
    "viewer": "member",
    "owner": "owner",
    "member": "member",
}


@dataclass(frozen=True)
class ResourceRef:
    type: str
    scope: str = "global"
    organization_code: str | None = None
    owner_user_id: str | None = None


def normalize_org_role(role: str) -> str | None:
    normalized = role.strip().lower()
    if normalized in ORG_ROLES:
        return normalized
    return LEGACY_ROLE_TO_ORG_ROLE.get(normalized)


def user_org_roles(user: RbacUser) -> set[str]:
    return {role for raw_role in user.roles if (role := normalize_org_role(raw_role))}


def authorize(user: RbacUser, action: str, resource: ResourceRef) -> bool:
    """Single RBAC gate for login-required services.

    This is deliberately small and explicit. Route handlers may still choose
    resource names, but all allow/deny semantics should flow through here.
    """

    if user.is_superadmin or "super_admin" in user.roles:
        return True

    if resource.scope == "personal":
        if resource.owner_user_id and resource.owner_user_id != user.user_id:
            return False
        return action in READ_ACTIONS

    if resource.organization_code and resource.organization_code not in user.organization_codes:
        return False

    roles = user_org_roles(user)
    if "owner" in roles:
        return True
    if "admin" in roles:
        return action in READ_ACTIONS or action in WRITE_ACTIONS
    if "member" in roles:
        return action in READ_ACTIONS
    return False


def require_permission(action: str, resource: ResourceRef):
    from app.security.admin_auth import get_current_admin_user

    async def _require(user: Annotated[RbacUser, Depends(get_current_admin_user)]):
        if not authorize(user, action, resource):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Permission denied: {action} {resource.type}",
            )
        return user

    return _require


def authorize_legacy_admin_roles(user: RbacUser, allowed_roles: tuple[str, ...]) -> bool:
    """Compatibility bridge for existing routes using viewer/admin/super_admin."""

    if user.is_superadmin or "super_admin" in user.roles:
        return "super_admin" in allowed_roles or bool(set(allowed_roles).intersection({"viewer", "admin"}))

    expanded_roles = set(user.roles)
    org_roles = user_org_roles(user)
    if "owner" in org_roles:
        expanded_roles.update({"owner", "admin", "viewer"})
    if "admin" in org_roles:
        expanded_roles.update({"admin", "viewer"})
    if "member" in org_roles:
        expanded_roles.update({"member", "viewer"})
    return bool(expanded_roles.intersection(allowed_roles))
