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


class ManifestItem(BaseModel):
    """One track as it was approved when the render was requested."""

    track_id: UUID
    title: str
    position: int
    approval_event_id: int | None = None
    approval_id: int | None = None  # the approvals row this render relied on (new manifests)
    self_approved: bool | None = None  # default covers requests created before Step 1.6


class RenderRequestRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    playlist_id: UUID
    render_type: RenderType
    status: str
    manifest: list[ManifestItem]
    requested_by: str
    created_at: UtcDatetime
