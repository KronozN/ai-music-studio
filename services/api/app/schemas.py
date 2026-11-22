from datetime import date, datetime, timezone
from typing import Annotated, Any, Literal
from uuid import UUID

from pydantic import (
    AfterValidator,
    BaseModel,
    ConfigDict,
    Field,
    HttpUrl,
    field_validator,
    model_validator,
)

from app.enums import EvidenceKind, RenderType, RightsBasis, RightsStatus, SourceType


def _as_utc(value: datetime) -> datetime:
    # SQLite returns naive datetimes; without this the browser would read UTC as local time.
    if value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc)


UtcDatetime = Annotated[datetime, AfterValidator(_as_utc)]


# ---------- playlists ----------
class PlaylistCreate(BaseModel):
    name: str = Field(min_length=2, max_length=120)
    description: str | None = Field(default=None, max_length=1000)
    genres: list[str] = Field(min_length=1, max_length=8)
    target_duration_minutes: int = Field(ge=30, le=60)
    mood: str | None = Field(default=None, max_length=80)

    @field_validator("genres")
    @classmethod
    def clean_genres(cls, value: list[str]) -> list[str]:
        cleaned = [g.strip() for g in value if g.strip()]
        if not cleaned:
            raise ValueError("at least one non-empty genre is required")
        return cleaned


class PlaylistRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    name: str
    description: str | None
    genres: list[str]
    target_duration_minutes: int
    mood: str | None
    status: str
    created_at: UtcDatetime


# ---------- tracks and rights ----------
class TrackCreate(BaseModel):
    title: str = Field(min_length=1, max_length=200)
    source_type: SourceType
    artist_or_provider: str | None = Field(default=None, max_length=200)
    source_url: HttpUrl | None = None
    duration_seconds: int | None = Field(default=None, ge=1, le=86_400)

    @field_validator("title")
    @classmethod
    def strip_title(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("title must not be blank")
        return value


class TrackRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    title: str
    source_type: SourceType
    artist_or_provider: str | None
    source_url: str | None
    duration_seconds: int | None
    rights_status: RightsStatus
    effective_rights_status: str
    created_at: UtcDatetime


class RightsUpdate(BaseModel):
    composition_basis: RightsBasis
    recording_basis: RightsBasis
    commercial_use_allowed: bool | None = None
    youtube_use_allowed: bool | None = None
    attribution_required: bool = False
    attribution_text: str | None = Field(default=None, max_length=1000)
    licence_terms_ref: str | None = Field(default=None, max_length=500)
    licence_expires_on: date | None = None

    @field_validator("attribution_text", "licence_terms_ref")
    @classmethod
    def blank_to_none(cls, value: str | None) -> str | None:
        if value is None:
            return None
        value = value.strip()
        return value or None


class RightsRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    composition_basis: RightsBasis
    recording_basis: RightsBasis
    commercial_use_allowed: bool | None
    youtube_use_allowed: bool | None
    attribution_required: bool
    attribution_text: str | None
    licence_terms_ref: str | None
    licence_expires_on: date | None
    updated_at: UtcDatetime


class EvidenceCreate(BaseModel):
    kind: EvidenceKind
    description: str = Field(min_length=1, max_length=500)
    reference: str = Field(min_length=1, max_length=2000)


class EvidenceRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    kind: EvidenceKind
    description: str
    reference: str
    added_by: str
    created_at: UtcDatetime


class EventRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    event: str
    from_status: str | None
    to_status: str
    actor: str
    comments: str | None
    created_at: UtcDatetime


class TrackDetail(TrackRead):
    rights: RightsRead
    evidence: list[EvidenceRead]
    events: list[EventRead]
    unmet_requirements: list[str] = []


class DecisionRequest(BaseModel):
    decision: Literal["APPROVED", "REJECTED"]
    comments: str | None = Field(default=None, max_length=2000)

    @model_validator(mode="after")
    def rejection_needs_reason(self) -> "DecisionRequest":
        if self.decision == "REJECTED" and not (self.comments or "").strip():
            raise ValueError("comments are required when rejecting")
        return self


# ---------- playlist items and rendering ----------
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