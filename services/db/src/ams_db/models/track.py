import uuid
from datetime import date, datetime

from ams_core.licences import earliest_expiry
from sqlalchemy import (
    BigInteger,
    Boolean,
    Date,
    DateTime,
    ForeignKey,
    Identity,
    Integer,
    String,
    Text,
    Uuid,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from ams_db.base import Base
from ams_db.models.common import utc_now


class Track(Base):
    __tablename__ = "tracks"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    title: Mapped[str] = mapped_column(String(200))
    source_type: Mapped[str] = mapped_column(String(20))
    artist_or_provider: Mapped[str | None] = mapped_column(String(200), nullable=True)
    source_url: Mapped[str | None] = mapped_column(String(2000), nullable=True)
    duration_seconds: Mapped[int | None] = mapped_column(Integer, nullable=True)
    rights_status: Mapped[str] = mapped_column(String(20), default="PENDING", index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)

    events: Mapped[list["RightsEvent"]] = relationship(
        order_by="RightsEvent.id", cascade="all, delete-orphan", lazy="selectin"
    )
    licences: Mapped[list["MusicLicense"]] = relationship(
        order_by="MusicLicense.scope", cascade="all, delete-orphan", lazy="selectin"
    )
    evidence: Mapped[list["LicenseEvidence"]] = relationship(
        order_by="LicenseEvidence.id", cascade="all, delete-orphan", lazy="selectin"
    )
    approvals: Mapped[list["Approval"]] = relationship(
        order_by="Approval.id", cascade="all, delete-orphan", lazy="selectin"
    )
    audio_files: Mapped[list["MediaAsset"]] = relationship(
        order_by="MediaAsset.id", lazy="selectin"
    )
    workspace_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("workspaces.id"))

    # Set together when the track is removed (ADR-0026). The row stays as a record.
    removed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    removed_by: Mapped[str | None] = mapped_column(String(120), nullable=True)
    removed_by_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, nullable=True)
    removal_reason: Mapped[str | None] = mapped_column(String(20), nullable=True)
    removal_note: Mapped[str | None] = mapped_column(Text, nullable=True)
    audio_erased_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    @property
    def audio(self) -> "MediaAsset | None":
        """The current audio file: the newest one."""
        return self.audio_files[-1] if self.audio_files else None

    @property
    def has_audio(self) -> bool:
        return bool(self.audio_files)

    @property
    def effective_rights_status(self) -> str:
        """Stored status, except an approved track with a lapsed licence is EXPIRED."""
        expiry = earliest_expiry(self)
        if self.rights_status == "APPROVED" and expiry is not None and expiry < date.today():
            return "EXPIRED"
        return self.rights_status


class RightsEvent(Base):
    """Append-only audit log of every rights state change."""

    __tablename__ = "rights_events"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    track_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("tracks.id"), index=True)
    event: Mapped[str] = mapped_column(String(30))
    from_status: Mapped[str | None] = mapped_column(String(20), nullable=True)
    to_status: Mapped[str] = mapped_column(String(20))
    actor: Mapped[str] = mapped_column(String(120))
    actor_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, nullable=True)
    comments: Mapped[str | None] = mapped_column(Text, nullable=True)
    self_approved: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)
    workspace_id: Mapped[uuid.UUID] = mapped_column(Uuid)


class MusicLicense(Base):
    """One row per (track, scope): the composition and the recording are licensed separately."""

    __tablename__ = "music_licenses"

    track_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("tracks.id"), primary_key=True)
    scope: Mapped[str] = mapped_column(String(20), primary_key=True)
    workspace_id: Mapped[uuid.UUID] = mapped_column(Uuid)
    basis: Mapped[str] = mapped_column(String(20), default="UNKNOWN")
    rights_holder: Mapped[str | None] = mapped_column(String(200), nullable=True)
    source_ref: Mapped[str | None] = mapped_column(String(2000), nullable=True)
    acquired_on: Mapped[date | None] = mapped_column(Date, nullable=True)
    terms_version: Mapped[str | None] = mapped_column(String(100), nullable=True)
    terms_ref: Mapped[str | None] = mapped_column(String(500), nullable=True)
    commercial_use_allowed: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    youtube_use_allowed: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    attribution_required: Mapped[bool] = mapped_column(Boolean, default=False)
    attribution_text: Mapped[str | None] = mapped_column(Text, nullable=True)
    restrictions: Mapped[str | None] = mapped_column(Text, nullable=True)
    territory: Mapped[str] = mapped_column(String(100), default="WORLDWIDE")
    valid_from: Mapped[date | None] = mapped_column(Date, nullable=True)
    valid_until: Mapped[date | None] = mapped_column(Date, nullable=True)
    content_id_conditions: Mapped[str | None] = mapped_column(Text, nullable=True)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, onupdate=utc_now
    )


class LicenseEvidence(Base):
    """Append-only evidence; `applies_to` is COMPOSITION, RECORDING or BOTH."""

    __tablename__ = "license_evidence"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    track_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("tracks.id"), index=True)
    workspace_id: Mapped[uuid.UUID] = mapped_column(Uuid)
    applies_to: Mapped[str] = mapped_column(String(20))
    kind: Mapped[str] = mapped_column(String(30))
    description: Mapped[str] = mapped_column(String(500))
    reference: Mapped[str | None] = mapped_column(String(2000), nullable=True)
    storage_path: Mapped[str | None] = mapped_column(String(500), nullable=True)
    file_name: Mapped[str | None] = mapped_column(String(120), nullable=True)
    content_type: Mapped[str | None] = mapped_column(String(100), nullable=True)
    size_bytes: Mapped[int | None] = mapped_column(Integer, nullable=True)
    sha256: Mapped[str | None] = mapped_column(String(64), nullable=True)
    added_by: Mapped[str] = mapped_column(String(120))
    added_by_id: Mapped[uuid.UUID] = mapped_column(Uuid)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)


class Approval(Base):
    """One reviewer decision (APPROVED, REJECTED or REVOKED). Append-only."""

    __tablename__ = "approvals"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    track_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("tracks.id"), index=True)
    workspace_id: Mapped[uuid.UUID] = mapped_column(Uuid)
    decision: Mapped[str] = mapped_column(String(20))
    decided_by: Mapped[str] = mapped_column(String(120))
    decided_by_id: Mapped[uuid.UUID] = mapped_column(Uuid)
    comments: Mapped[str | None] = mapped_column(Text, nullable=True)
    self_approved: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)


class MediaAsset(Base):
    """One audio file of a track (ADR-0025). Append-only; the newest one is current."""

    __tablename__ = "media_assets"

    id: Mapped[int] = mapped_column(BigInteger, Identity(always=True), primary_key=True)
    workspace_id: Mapped[uuid.UUID] = mapped_column(Uuid)
    track_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("tracks.id"))
    kind: Mapped[str] = mapped_column(String(20), default="AUDIO")
    storage_path: Mapped[str] = mapped_column(String(500))
    file_name: Mapped[str] = mapped_column(String(120))
    content_type: Mapped[str] = mapped_column(String(100))
    size_bytes: Mapped[int] = mapped_column(Integer)
    sha256: Mapped[str] = mapped_column(String(64))
    duration_ms: Mapped[int] = mapped_column(Integer)
    sample_rate: Mapped[int] = mapped_column(Integer)
    channels: Mapped[int] = mapped_column(Integer)
    tags: Mapped[dict | None] = mapped_column(JSONB, nullable=True)
    added_by: Mapped[str] = mapped_column(String(120))
    added_by_id: Mapped[uuid.UUID] = mapped_column(Uuid)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)
