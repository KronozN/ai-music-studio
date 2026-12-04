import uuid
from datetime import date, datetime

from sqlalchemy import Boolean, Date, DateTime, ForeignKey, Integer, String, Text, Uuid
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db import Base
from app.models.common import utc_now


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

    rights: Mapped["TrackRights"] = relationship(
        back_populates="track", uselist=False, cascade="all, delete-orphan", lazy="selectin"
    )
    evidence: Mapped[list["RightsEvidence"]] = relationship(
        order_by="RightsEvidence.id", cascade="all, delete-orphan", lazy="selectin"
    )
    events: Mapped[list["RightsEvent"]] = relationship(
        order_by="RightsEvent.id", cascade="all, delete-orphan", lazy="selectin"
    )
    licences: Mapped[list["MusicLicense"]] = relationship(
        order_by="MusicLicense.scope", cascade="all, delete-orphan", lazy="selectin"
    )
    licence_evidence: Mapped[list["LicenseEvidence"]] = relationship(
        order_by="LicenseEvidence.id", cascade="all, delete-orphan", lazy="selectin"
    )
    approvals: Mapped[list["Approval"]] = relationship(
        order_by="Approval.id", cascade="all, delete-orphan", lazy="selectin"
    )
    workspace_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("workspaces.id"))

    @property
    def effective_rights_status(self) -> str:
        """Stored status, except an approved track whose licence has lapsed is EXPIRED."""
        r = self.rights
        if (
            self.rights_status == "APPROVED"
            and r is not None
            and r.licence_expires_on is not None
            and r.licence_expires_on < date.today()
        ):
            return "EXPIRED"
        return self.rights_status


class TrackRights(Base):
    __tablename__ = "track_rights"

    track_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("tracks.id"), primary_key=True)
    composition_basis: Mapped[str] = mapped_column(String(20), default="UNKNOWN")
    recording_basis: Mapped[str] = mapped_column(String(20), default="UNKNOWN")
    commercial_use_allowed: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    youtube_use_allowed: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    attribution_required: Mapped[bool] = mapped_column(Boolean, default=False)
    attribution_text: Mapped[str | None] = mapped_column(Text, nullable=True)
    licence_terms_ref: Mapped[str | None] = mapped_column(String(500), nullable=True)
    licence_expires_on: Mapped[date | None] = mapped_column(Date, nullable=True)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, onupdate=utc_now
    )

    track: Mapped["Track"] = relationship(back_populates="rights")
    workspace_id: Mapped[uuid.UUID] = mapped_column(Uuid)


class RightsEvidence(Base):
    """Append-only: there is deliberately no delete endpoint."""

    __tablename__ = "rights_evidence"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    track_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("tracks.id"), index=True)
    kind: Mapped[str] = mapped_column(String(30))
    description: Mapped[str] = mapped_column(String(500))
    reference: Mapped[str] = mapped_column(String(2000))
    added_by: Mapped[str] = mapped_column(String(120))
    added_by_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)
    workspace_id: Mapped[uuid.UUID] = mapped_column(Uuid)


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
    reference: Mapped[str] = mapped_column(String(2000))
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
