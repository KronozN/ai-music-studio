from datetime import date
from typing import Literal
from uuid import UUID

from ams_core.enums import EvidenceKind, RightsBasis, RightsStatus, SourceType
from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    HttpUrl,
    field_validator,
    model_validator,
)

from app.schemas.common import UtcDatetime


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
    self_approved: bool = False
    created_at: UtcDatetime


class TrackDetail(TrackRead):
    rights: RightsRead
    evidence: list[EvidenceRead]
    events: list[EventRead]
    unmet_requirements: list[str] = []


class DecisionRequest(BaseModel):
    decision: Literal["APPROVED", "REJECTED"]
    comments: str | None = Field(default=None, max_length=2000)
    self_approved: bool = False

    @model_validator(mode="after")
    def rejection_needs_reason(self) -> "DecisionRequest":
        if self.decision == "REJECTED" and not (self.comments or "").strip():
            raise ValueError("comments are required when rejecting")
        return self
