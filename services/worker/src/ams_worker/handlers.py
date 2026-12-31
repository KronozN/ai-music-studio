"""The work inside each step. A handler gets a context and returns what to store as output.

A step can run more than once (a crash, a retry), so a handler must be safe to repeat.
"""

from collections.abc import Callable
from dataclasses import dataclass
from uuid import UUID

from ams_core.jobs import JobKind
from ams_db.models import Playlist, PlaylistTrack
from sqlalchemy import func, select
from sqlalchemy.orm import Session, sessionmaker


@dataclass(frozen=True)
class StepContext:
    sessions: sessionmaker[Session]
    workspace_id: UUID
    job_id: UUID
    playlist_id: UUID
    attempt: int


Handler = Callable[[StepContext], dict]


def _check_prepare(ctx: StepContext) -> dict:
    with ctx.sessions() as db:
        name = db.scalar(
            select(Playlist.name).where(
                Playlist.workspace_id == ctx.workspace_id, Playlist.id == ctx.playlist_id
            )
        )
        tracks = db.scalar(
            select(func.count())
            .select_from(PlaylistTrack)
            .where(
                PlaylistTrack.workspace_id == ctx.workspace_id,
                PlaylistTrack.playlist_id == ctx.playlist_id,
            )
        )
    return {"playlist": name, "tracks": tracks}


def _check_finish(_: StepContext) -> dict:
    return {"checked": True}


HANDLERS: dict[tuple[str, str], Handler] = {
    (JobKind.PIPELINE_CHECK, "prepare"): _check_prepare,
    (JobKind.PIPELINE_CHECK, "finish"): _check_finish,
}
