from dataclasses import dataclass
from uuid import UUID

from sqlalchemy.orm import Session, sessionmaker


@dataclass(frozen=True)
class StepContext:
    sessions: sessionmaker[Session]
    workspace_id: UUID
    job_id: UUID
    playlist_id: UUID | None  # None for a job that is not about a playlist
    stage_id: int
    attempt: int
