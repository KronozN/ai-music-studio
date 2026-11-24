from typing import Annotated

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.api.deps import require_user
from app.core.security import AuthUser
from app.db import get_db
from app.schemas import MeResponse, UserInfo, WorkspaceInfo
from app.services import workspaces

router = APIRouter(tags=["me"])


@router.get("/me", response_model=MeResponse)
def get_me(
    user: Annotated[AuthUser, Depends(require_user)],
    db: Annotated[Session, Depends(get_db)],
):
    workspace, member = workspaces.ensure_personal_workspace(db, user)
    return MeResponse(
        user=UserInfo(id=user.id, email=user.email),
        workspace=WorkspaceInfo(id=workspace.id, name=workspace.name, role=member.role),
    )