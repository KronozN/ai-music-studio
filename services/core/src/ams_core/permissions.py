from enum import StrEnum

from ams_core.enums import WorkspaceRole


class Permission(StrEnum):
    READ = "READ"
    EDIT_CONTENT = (
        "EDIT_CONTENT"  # playlists, tracks, rights details, evidence, submit for review
    )
    REVIEW_RIGHTS = "REVIEW_RIGHTS"  # approve or reject a rights submission
    REQUEST_RENDER = "REQUEST_RENDER"
    PUBLISH = "PUBLISH"  # defined now, used from Phase 8


ROLE_PERMISSIONS: dict[WorkspaceRole, frozenset[Permission]] = {
    WorkspaceRole.OWNER: frozenset(Permission),
    WorkspaceRole.PRODUCER: frozenset(
        {Permission.READ, Permission.EDIT_CONTENT, Permission.REQUEST_RENDER}
    ),
    WorkspaceRole.REVIEWER: frozenset({Permission.READ, Permission.REVIEW_RIGHTS}),
    WorkspaceRole.PUBLISHER: frozenset(
        {Permission.READ, Permission.REQUEST_RENDER, Permission.PUBLISH}
    ),
    WorkspaceRole.VIEWER: frozenset({Permission.READ}),
}


def permissions_for(role: str) -> frozenset[Permission]:
    """Permissions for a role name. An unknown role gets nothing (fail closed)."""
    try:
        return ROLE_PERMISSIONS[WorkspaceRole(role)]
    except ValueError:
        return frozenset()


def can(role: str, permission: Permission) -> bool:
    return permission in permissions_for(role)
