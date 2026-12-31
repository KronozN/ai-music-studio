import logging
from dataclasses import dataclass
from functools import lru_cache
from typing import Annotated
from uuid import UUID

from ams_core.permissions import Permission, can
from fastapi import Depends, Header, HTTPException, Security, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.security import (
    AuthError,
    AuthUnavailable,
    AuthUser,
    TokenVerifier,
    get_token_verifier,
)
from app.db import get_db
from app.services import workspaces
from app.services.storage import EvidenceStorage, SupabaseStorage

logger = logging.getLogger(__name__)

bearer_scheme = HTTPBearer(auto_error=False, description="Supabase access token")


def _unauthorized(detail: str) -> HTTPException:
    return HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail=detail,
        headers={"WWW-Authenticate": "Bearer"},
    )


def require_user(
    credentials: Annotated[HTTPAuthorizationCredentials | None, Security(bearer_scheme)],
    verifier: Annotated[TokenVerifier, Depends(get_token_verifier)],
) -> AuthUser:
    """Verify the bearer token. This is a plain def, so FastAPI runs it in a worker thread."""
    if credentials is None:
        raise _unauthorized("Missing bearer token.")
    try:
        return verifier.verify(credentials.credentials)
    except AuthUnavailable as exc:
        logger.error("Token verification unavailable: %s", exc)
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Authentication is temporarily unavailable.",
        ) from exc
    except AuthError as exc:
        logger.warning("Rejected token: %s", exc)
        raise _unauthorized("Invalid or expired token.") from exc


@dataclass(frozen=True)
class RequestContext:
    """Who is calling, which workspace every query is limited to, and in what role."""

    user: AuthUser
    workspace_id: UUID
    role: str


def get_request_context(
    user: Annotated[AuthUser, Depends(require_user)],
    db: Annotated[Session, Depends(get_db)],
    x_workspace_id: Annotated[str | None, Header()] = None,
) -> RequestContext:
    # Every user always has a personal workspace. It is the default.
    _personal, personal_member = workspaces.ensure_personal_workspace(db, user)

    value = (x_workspace_id or "").strip()
    if not value:
        member = personal_member
    else:
        try:
            workspace_id = UUID(value)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail="X-Workspace-Id must be a UUID.") from exc
        found = workspaces.get_membership(db, user.id, workspace_id)
        if found is None:
            # Not a member: indistinguishable from a workspace that does not exist.
            raise HTTPException(status_code=404, detail="Workspace not found")
        member = found

    return RequestContext(user=user, workspace_id=member.workspace_id, role=member.role)


def require_permission(*allowed: Permission):
    """Any one of the permissions is enough."""

    def dependency(
        ctx: Annotated[RequestContext, Depends(get_request_context)],
    ) -> RequestContext:
        if not any(can(ctx.role, permission) for permission in allowed):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Your role ({ctx.role}) is not allowed to do this.",
            )
        return ctx

    return dependency


@lru_cache
def _supabase_storage(bucket: str) -> SupabaseStorage:
    return SupabaseStorage(
        settings.supabase_url or "", settings.supabase_service_role_key or "", bucket
    )


def _storage(bucket: str) -> SupabaseStorage:
    if not (settings.supabase_url and settings.supabase_service_role_key):
        raise HTTPException(
            status_code=503, detail="File storage is not configured on this server."
        )
    return _supabase_storage(bucket)


def get_evidence_storage() -> EvidenceStorage:
    return _storage(settings.evidence_bucket)


def get_media_storage() -> EvidenceStorage:
    return _storage(settings.media_bucket)


def get_media_storage_if_configured() -> EvidenceStorage | None:
    """For removing a track, which must work even when its files cannot be erased yet."""
    try:
        return get_media_storage()
    except HTTPException:
        return None


CanRead = Annotated[RequestContext, Depends(require_permission(Permission.READ))]
CanEdit = Annotated[RequestContext, Depends(require_permission(Permission.EDIT_CONTENT))]
CanReview = Annotated[RequestContext, Depends(require_permission(Permission.REVIEW_RIGHTS))]
CanRemove = Annotated[
    RequestContext,
    Depends(require_permission(Permission.EDIT_CONTENT, Permission.REVIEW_RIGHTS)),
]
CanRequestRender = Annotated[RequestContext, Depends(require_permission(Permission.REQUEST_RENDER))]
