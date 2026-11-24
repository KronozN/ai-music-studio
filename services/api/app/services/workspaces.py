from ams_core.enums import WorkspaceRole
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.security import AuthUser
from app.models import Workspace, WorkspaceMember

PERSONAL_WORKSPACE_NAME = "Personal workspace"


def _find_personal(db: Session, user_id) -> Workspace | None:
    return db.scalar(select(Workspace).where(Workspace.personal_owner_id == user_id))


def ensure_personal_workspace(db: Session, user: AuthUser) -> tuple[Workspace, WorkspaceMember]:
    """Return the user's personal workspace and membership, creating both on first use."""
    workspace = _find_personal(db, user.id)
    if workspace is None:
        workspace = Workspace(
            name=PERSONAL_WORKSPACE_NAME, personal_owner_id=user.id, created_by=user.id
        )
        workspace.members.append(
            WorkspaceMember(user_id=user.id, role=WorkspaceRole.OWNER.value)
        )
        db.add(workspace)
        try:
            db.commit()
        except IntegrityError:
            # A concurrent first request created it. The unique constraint made us lose safely.
            db.rollback()
            workspace = _find_personal(db, user.id)
            if workspace is None:
                raise

    member = db.get(WorkspaceMember, (workspace.id, user.id))
    if member is None:
        raise RuntimeError(f"Personal workspace {workspace.id} has no membership for its owner")
    return workspace, member