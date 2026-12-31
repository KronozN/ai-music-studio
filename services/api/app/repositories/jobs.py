from uuid import UUID

from ams_db.models import ProductionJob
from sqlalchemy import select
from sqlalchemy.orm import Session


def get(db: Session, workspace_id: UUID, job_id: UUID) -> ProductionJob | None:
    return db.scalar(
        select(ProductionJob).where(
            ProductionJob.workspace_id == workspace_id, ProductionJob.id == job_id
        )
    )


def get_by_key(db: Session, workspace_id: UUID, idempotency_key: str) -> ProductionJob | None:
    return db.scalar(
        select(ProductionJob).where(
            ProductionJob.workspace_id == workspace_id,
            ProductionJob.idempotency_key == idempotency_key,
        )
    )


def list_for_playlist(db: Session, workspace_id: UUID, playlist_id: UUID) -> list[ProductionJob]:
    """The newest jobs. The web app polls this, so it stays small."""
    return list(
        db.scalars(
            select(ProductionJob)
            .where(
                ProductionJob.workspace_id == workspace_id,
                ProductionJob.playlist_id == playlist_id,
            )
            .order_by(ProductionJob.created_at.desc())
            .limit(20)
        )
    )
