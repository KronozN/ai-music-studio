import uuid
from datetime import date, datetime, timezone

from sqlalchemy import (
    JSON,
    Boolean,
    Date,
    DateTime,
    ForeignKey,
    Integer,
    String,
    Text,
    Uuid,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db import Base


def _now() -> datetime:
    return datetime.now(timezone.utc)


class Playlist(Base):
    __tablename__ = "playlists"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    name: Mapped[str] = mapped_column(String(120))
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    genres: Mapped[list[str]] = mapped_column(JSON)
    target_duration_minutes: Mapped[int] = mapped_column(Integer)
    mood: Mapped[str | None] = mapped_column(String(80), nullable=True)
    status: Mapped[str] = mapped_column(String(20), default="DRAFT")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)


class Track(Base):
    __tablename__ = "tracks"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    title: Mapped[str] = mapped_column(String(200))
    source_type: Mapped[str] = mapped_column(String(20))
    artist_or_provider: Mapped[str | None] = mapped_column(String(200), nullable=True)
    source_url: Mapped[str | None] = mapped_column(String(2000), nullable=True)
    duration_seconds: Mapped[int | None] = mapped_column(Integer, nullable=True)
    rights_status: Mapped[str] = mapped_column(String(20), default="PENDING", index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)

    rights: Mapped["TrackRights"] = relationship(
        back_populates="track", uselist=False, cascade="all, delete-orphan", lazy="selectin"
    )
    evidence: Mapped[list["RightsEvidence"]] = relationship(
        order_by="RightsEvidence.id", cascade="all, delete-orphan", lazy="selectin"
    )
    events: Mapped[list["RightsEvent"]] = relationship(
        order_by="RightsEvent.id", cascade="all, delete-orphan", lazy="selectin"
    )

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

    track_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("tracks.id"), primary_key=True
    )
    composition_basis: Mapped[str] = mapped_column(String(20), default="UNKNOWN")
    recording_basis: Mapped[str] = mapped_column(String(20), default="UNKNOWN")
    commercial_use_allowed: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    youtube_use_allowed: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    attribution_required: Mapped[bool] = mapped_column(Boolean, default=False)
    attribution_text: Mapped[str | None] = mapped_column(Text, nullable=True)
    licence_terms_ref: Mapped[str | None] = mapped_column(String(500), nullable=True)
    licence_expires_on: Mapped[date | None] = mapped_column(Date, nullable=True)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_now, onupdate=_now
    )

    track: Mapped["Track"] = relationship(back_populates="rights")


class RightsEvidence(Base):
    """Append-only: there is deliberately no delete endpoint."""

    __tablename__ = "rights_evidence"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    track_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("tracks.id"), index=True)
    kind: Mapped[str] = mapped_column(String(30))
    description: Mapped[str] = mapped_column(String(500))
    reference: Mapped[str] = mapped_column(String(2000))
    added_by: Mapped[str] = mapped_column(String(120))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)


class RightsEvent(Base):
    """Append-only audit log of every rights state change."""

    __tablename__ = "rights_events"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    track_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("tracks.id"), index=True)
    event: Mapped[str] = mapped_column(String(30))
    from_status: Mapped[str | None] = mapped_column(String(20), nullable=True)
    to_status: Mapped[str] = mapped_column(String(20))
    actor: Mapped[str] = mapped_column(String(120))
    comments: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)


class PlaylistTrack(Base):
    __tablename__ = "playlist_tracks"

    playlist_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("playlists.id"), primary_key=True
    )
    track_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("tracks.id"), primary_key=True
    )
    position: Mapped[int] = mapped_column(Integer)
    added_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)


class RenderRequest(Base):
    __tablename__ = "render_requests"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    playlist_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("playlists.id"), index=True
    )
    render_type: Mapped[str] = mapped_column(String(10))
    status: Mapped[str] = mapped_column(String(20), default="QUEUED")
    manifest: Mapped[list] = mapped_column(JSON)
    requested_by: Mapped[str] = mapped_column(String(120))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)