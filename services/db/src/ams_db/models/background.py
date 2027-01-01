import uuid
from datetime import datetime

from sqlalchemy import BigInteger, Boolean, DateTime, ForeignKey, Identity, Integer, String, Uuid
from sqlalchemy.orm import Mapped, mapped_column, relationship

from ams_db.base import Base
from ams_db.models.common import utc_now


class PlaylistBackground(Base):
    """A picture for a playlist's videos (ADR-0029). The newest one is current."""

    __tablename__ = "playlist_backgrounds"

    id: Mapped[int] = mapped_column(BigInteger, Identity(always=True), primary_key=True)
    workspace_id: Mapped[uuid.UUID] = mapped_column(Uuid)
    playlist_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("playlists.id"))
    storage_path: Mapped[str] = mapped_column(String(500))
    file_name: Mapped[str] = mapped_column(String(120))
    content_type: Mapped[str] = mapped_column(String(100))
    size_bytes: Mapped[int] = mapped_column(Integer)
    sha256: Mapped[str] = mapped_column(String(64))
    width: Mapped[int] = mapped_column(Integer)
    height: Mapped[int] = mapped_column(Integer)
    basis: Mapped[str] = mapped_column(String(20))
    source_ref: Mapped[str] = mapped_column(String(2000))
    attribution_text: Mapped[str | None] = mapped_column(String(1000), nullable=True)
    use_confirmed: Mapped[bool] = mapped_column(Boolean)
    status: Mapped[str] = mapped_column(String(20), default="PENDING_REVIEW")
    added_by: Mapped[str] = mapped_column(String(120))
    added_by_id: Mapped[uuid.UUID] = mapped_column(Uuid)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)
    removed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    erased_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    events: Mapped[list["PlaylistBackgroundEvent"]] = relationship(
        order_by="PlaylistBackgroundEvent.id", lazy="selectin"
    )


class PlaylistBackgroundEvent(Base):
    """Append-only record of who added, approved, refused or removed a picture."""

    __tablename__ = "playlist_background_events"

    id: Mapped[int] = mapped_column(BigInteger, Identity(always=True), primary_key=True)
    workspace_id: Mapped[uuid.UUID] = mapped_column(Uuid)
    background_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("playlist_backgrounds.id"))
    event: Mapped[str] = mapped_column(String(20))
    actor: Mapped[str] = mapped_column(String(120))
    actor_id: Mapped[uuid.UUID] = mapped_column(Uuid)
    comments: Mapped[str | None] = mapped_column(String, nullable=True)
    self_approved: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)
