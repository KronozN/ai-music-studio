import uuid
from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import BigInteger, DateTime, ForeignKey, String, Uuid
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from ams_db.base import Base
from ams_db.models.common import utc_now

if TYPE_CHECKING:
    from ams_db.models.job import ProductionJob


class RenderRequest(Base):
    __tablename__ = "render_requests"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    playlist_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("playlists.id"), index=True)
    render_type: Mapped[str] = mapped_column(String(10))
    status: Mapped[str] = mapped_column(String(20), default="QUEUED")
    manifest: Mapped[list] = mapped_column(JSONB)
    requested_by: Mapped[str] = mapped_column(String(120))
    requested_by_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)
    workspace_id: Mapped[uuid.UUID] = mapped_column(Uuid)

    # None for requests from before videos could be made (ADR-0028).
    job_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("production_jobs.id"), nullable=True
    )
    storage_path: Mapped[str | None] = mapped_column(String(500), nullable=True)
    links: Mapped[dict | None] = mapped_column(JSONB, nullable=True)  # secret: never log or return

    # The picture it shows; None is the plain background (ADR-0029).
    background_id: Mapped[int | None] = mapped_column(
        BigInteger, ForeignKey("playlist_backgrounds.id"), nullable=True
    )
    # Set when a track in the video was removed: it is never shown again.
    withdrawn_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    job: Mapped["ProductionJob | None"] = relationship(lazy="selectin")

    @property
    def job_status(self) -> str | None:
        return self.job.status if self.job else None
