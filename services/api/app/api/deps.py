import logging
from dataclasses import dataclass
from typing import Annotated
from uuid import UUID

from fastapi import Depends, Header, HTTPException, Security, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from app.core.security import (
    AuthError,
    AuthUnavailable,
    AuthUser,
    TokenVerifier,
    get_token_verifier,
)
from app.db import get_db
from app.services import workspaces

logger = logging.getLogger(__name__)

bearer_scheme = HTTPBearer(auto_error=False, description="Supabase access token")


def get_actor(x_actor: Annotated[str | None, Header()] = None) -> str:
    # PLACEHOLDER until Step 1.6 replaces it with the verified user.
    value = (x_actor or "").strip()
    return value[:120] if len(value) >= 2 else "anonymous"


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
    """Who is calling, and which workspace every query must be limited to."""

    user: AuthUser
    workspace_id: UUID
    role: str


def get_request_context(
    user: Annotated[AuthUser, Depends(require_user)],
    db: Annotated[Session, Depends(get_db)],
) -> RequestContext:
    _workspace, member = workspaces.ensure_personal_workspace(db, user)
    return RequestContext(user=user, workspace_id=member.workspace_id, role=member.role)


Context = Annotated[RequestContext, Depends(get_request_context)]