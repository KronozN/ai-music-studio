from typing import Annotated

from ams_core.permissions import permissions_for
from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.api.deps import CanRead
from app.db import get_db
from app.schemas import MeResponse, UserInfo, WorkspaceInfo
from app.services import workspaces

router = APIRouter(tags=["me"])


@router.get("/me", response_model=MeResponse)
def get_me(ctx: CanRead, db: Annotated[Session, Depends(get_db)]):
    workspace = workspaces.get_workspace(db, ctx.workspace_id)
    return MeResponse(
        user=UserInfo(id=ctx.user.id, email=ctx.user.email),
        workspace=WorkspaceInfo(id=workspace.id, name=workspace.name, role=ctx.role),
        permissions=sorted(p.value for p in permissions_for(ctx.role)),
    )
