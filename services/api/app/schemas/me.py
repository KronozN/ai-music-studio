from uuid import UUID

from ams_core.enums import WorkspaceRole
from pydantic import BaseModel


class UserInfo(BaseModel):
    id: UUID
    email: str | None
   


class WorkspaceInfo(BaseModel):
    id: UUID
    name: str
    role: WorkspaceRole


class MeResponse(BaseModel):
    user: UserInfo
    workspace: WorkspaceInfo
    permissions: list[str]