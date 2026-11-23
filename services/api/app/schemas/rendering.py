from typing import Any
from uuid import UUID

from ams_core.enums import RenderType
from pydantic import BaseModel, ConfigDict

from app.schemas.common import UtcDatetime
from app.schemas.tracks import TrackRead


class PlaylistTrackAdd(BaseModel):
    track_id: UUID


class PlaylistTrackRead(BaseModel):
    position: int
    track: TrackRead


class Blocker(BaseModel):
    track_id: UUID | None = None
    title: str | None = None
    position: int | None = None
    reason: str


class RenderReadiness(BaseModel):
    playlist_id: UUID
    ready: bool
    blockers: list[Blocker]


class RenderRequestCreate(BaseModel):
    render_type: RenderType = RenderType.PREVIEW


class RenderRequestRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    playlist_id: UUID
    render_type: str
    status: str
    manifest: list[dict[str, Any]]
    requested_by: str
    created_at: UtcDatetime