import re
from datetime import date
from typing import Literal
from uuid import UUID

from ams_core.enums import EvidenceKind, RemovalReason, RightsBasis, RightsStatus, SourceType
from ams_core.licences import EvidenceCoverage, LicenceScope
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


class TrackUpdate(BaseModel):
    """The length is not part of the rights record, so changing it never affects an approval."""

    duration_seconds: int = Field(ge=1, le=86_400)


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
    has_audio: bool
    created_at: UtcDatetime


class AudioTags(BaseModel):
    """What the file says about itself. Unchecked: a suggestion, never proof of rights."""

    model_config = ConfigDict(from_attributes=True)

    title: str | None = None
    artist: str | None = None
    album: str | None = None
    copyright: str | None = None
    publisher: str | None = None
    licence: str | None = None
    licence_url: str | None = None
    isrc: str | None = None


class AudioInspection(BaseModel):
    duration_seconds: int
    tags: AudioTags


class AudioRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    file_name: str
    content_type: str
    size_bytes: int
    sha256: str
    duration_ms: int
    sample_rate: int
    channels: int
    tags: AudioTags | None
    added_by: str
    created_at: UtcDatetime


class LicenceUpdate(BaseModel):
    """One scope's licence: the composition or the recording, never both at once."""

    basis: RightsBasis
    rights_holder: str | None = Field(default=None, max_length=200)
    source_ref: str | None = Field(default=None, max_length=2000)
    acquired_on: date | None = None
    terms_version: str | None = Field(default=None, max_length=100)
    terms_ref: str | None = Field(default=None, max_length=500)
    commercial_use_allowed: bool | None = None
    youtube_use_allowed: bool | None = None
    attribution_required: bool = False
    attribution_text: str | None = Field(default=None, max_length=1000)
    restrictions: str | None = Field(default=None, max_length=2000)
    territory: str = Field(default="WORLDWIDE", max_length=100)
    valid_from: date | None = None
    valid_until: date | None = None
    content_id_conditions: str | None = Field(default=None, max_length=2000)

    @field_validator(
        "rights_holder",
        "source_ref",
        "terms_version",
        "terms_ref",
        "attribution_text",
        "restrictions",
        "content_id_conditions",
    )
    @classmethod
    def blank_to_none(cls, value: str | None) -> str | None:
        if value is None:
            return None
        value = value.strip()
        return value or None

    @field_validator("territory")
    @classmethod
    def territory_not_blank(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("territory must not be blank")
        return value

    @model_validator(mode="after")
    def validity_range_is_ordered(self) -> "LicenceUpdate":
        if self.valid_from and self.valid_until and self.valid_until < self.valid_from:
            raise ValueError("valid_until must not be before valid_from")
        return self


class LicenceRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    scope: LicenceScope
    basis: RightsBasis
    rights_holder: str | None
    source_ref: str | None
    acquired_on: date | None
    terms_version: str | None
    terms_ref: str | None
    commercial_use_allowed: bool | None
    youtube_use_allowed: bool | None
    attribution_required: bool
    attribution_text: str | None
    restrictions: str | None
    territory: str
    valid_from: date | None
    valid_until: date | None
    content_id_conditions: str | None
    updated_at: UtcDatetime


_BLOCKED_URL_SCHEMES = ("javascript:", "data:", "vbscript:", "file:")

_DANGEROUS_SCHEMES = {"javascript", "data", "vbscript", "file"}
_SCHEME = re.compile(r"^([a-z][a-z0-9+.\-]*):")


def validate_reference(value: str) -> str:
    cleaned = value.strip()
    if not cleaned:
        raise ValueError("Reference cannot be blank.")
    # Squash whitespace and control characters so "java\nscript:" is seen as javascript:.
    squashed = re.sub(r"[\x00-\x20]", "", cleaned).lower()
    match = _SCHEME.match(squashed)
    if match:
        scheme = match.group(1)
        head = cleaned.split(":", 1)[0]
        # Free text such as "Contract ref: 123" has whitespace before the colon.
        looks_like_link = scheme in _DANGEROUS_SCHEMES or not re.search(r"\s", head)
        if looks_like_link and scheme not in {"http", "https"}:
            raise ValueError("Links must start with http:// or https://.")
    return cleaned


class EvidenceCreate(BaseModel):
    applies_to: EvidenceCoverage
    kind: EvidenceKind
    description: str = Field(min_length=1, max_length=500)
    reference: str = Field(min_length=1, max_length=2000)

    @field_validator("reference")
    @classmethod
    def reference_is_safe(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("reference must not be blank")
        # Browsers ignore whitespace and control characters inside a URL scheme.
        squashed = re.sub(r"[\x00-\x20]", "", value).lower()
        if squashed.startswith(_BLOCKED_URL_SCHEMES):
            raise ValueError("links must use http or https")
        return validate_reference(value)


class EvidenceRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    applies_to: EvidenceCoverage
    kind: EvidenceKind
    description: str
    reference: str | None
    added_by: str
    created_at: UtcDatetime
    file_name: str | None = None
    content_type: str | None = None
    size_bytes: int | None = None
    sha256: str | None = None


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


class ApprovalRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    decision: Literal["APPROVED", "REJECTED", "REVOKED"]
    decided_by: str
    comments: str | None
    self_approved: bool
    created_at: UtcDatetime


class TrackDetail(TrackRead):
    audio: AudioRead | None
    licences: list[LicenceRead]
    evidence: list[EvidenceRead]
    events: list[EventRead]
    approvals: list[ApprovalRead]
    unmet_requirements: list[str] = []
    also_used_by: list[str] = []  # other tracks with the same recording


class DecisionRequest(BaseModel):
    decision: Literal["APPROVED", "REJECTED"]
    audio_id: int | None = None  # the audio that was reviewed; needed if the track has any
    comments: str | None = Field(default=None, max_length=2000)

    @model_validator(mode="after")
    def rejection_needs_reason(self) -> "DecisionRequest":
        if self.decision == "REJECTED" and not (self.comments or "").strip():
            raise ValueError("comments are required when rejecting")
        return self


class RevokeRequest(BaseModel):
    reason: str = Field(max_length=2000)

    @field_validator("reason")
    @classmethod
    def reason_required(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("a reason is required to revoke an approval")
        return value


class TrackRemoval(BaseModel):
    reason: RemovalReason
    note: str | None = Field(default=None, max_length=1000)

    @model_validator(mode="after")
    def explain_when_it_matters(self) -> "TrackRemoval":
        self.note = (self.note or "").strip() or None
        if self.note is None and self.reason in (RemovalReason.COPYRIGHT, RemovalReason.OTHER):
            raise ValueError("say what happened, for example who claimed the copyright")
        return self


class RemovedTrackRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    title: str
    artist_or_provider: str | None
    removal_reason: RemovalReason
    removal_note: str | None
    removed_by: str
    removed_at: UtcDatetime
    audio_erased_at: UtcDatetime | None
