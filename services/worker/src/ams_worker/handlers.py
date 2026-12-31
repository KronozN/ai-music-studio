"""The work inside each step. A handler gets a context and returns what to store as output.

A step can run more than once (a crash, a retry), so a handler must be safe to repeat.
"""

from collections.abc import Callable
from functools import partial

import httpx
from ams_core.jobs import JobKind
from ams_db.models import Playlist, PlaylistTrack
from sqlalchemy import func, select

from ams_worker import audio_check, planner, render
from ams_worker.context import StepContext
from ams_worker.providers import PlannerProvider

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


def make_handlers(
    provider: PlannerProvider, http: httpx.Client | None = None
) -> dict[tuple[str, str], Handler]:
    http = http or httpx.Client(timeout=30)
    return {
        (JobKind.AUDIO_CHECK, "check"): partial(audio_check.check, http=http),
        (JobKind.RENDER_PREVIEW, "render"): partial(render.render, http=http),
        (JobKind.PIPELINE_CHECK, "prepare"): _check_prepare,
        (JobKind.PIPELINE_CHECK, "finish"): _check_finish,
        (JobKind.PLAYLIST_PLAN, "plan"): partial(planner.propose, provider=provider),
        (JobKind.PLAYLIST_PLAN, "apply"): planner.apply,
    }
