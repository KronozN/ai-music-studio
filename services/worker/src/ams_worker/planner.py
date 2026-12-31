"""The steps of a PLAYLIST_PLAN job: propose a plan, wait for a person, then apply it."""

from ams_core.enums import RightsStatus
from ams_core.planning import Brief, PlanTrack, plan_output, plan_problem
from ams_db.models import JobStage, Playlist, PlaylistTrack, Track
from ams_db.planning import NEEDS_LENGTHS, titles_without_length
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from ams_worker.budget import lock_owned, reserve, settle
from ams_worker.context import StepContext
from ams_worker.errors import PermanentStepError, StepError
from ams_worker.providers import PlannerProvider


def _plan_track(track: Track) -> PlanTrack:
    return PlanTrack(
        id=str(track.id),
        title=track.title,
        artist=track.artist_or_provider,
        duration_seconds=track.duration_seconds,
        rights_status=track.effective_rights_status,
    )


def _current(db: Session, ctx: StepContext) -> list[Track]:
    return list(
        db.scalars(
            select(Track)
            .join(PlaylistTrack, PlaylistTrack.track_id == Track.id)
            .where(
                Track.workspace_id == ctx.workspace_id,
                PlaylistTrack.workspace_id == ctx.workspace_id,
                PlaylistTrack.playlist_id == ctx.playlist_id,
            )
            .order_by(PlaylistTrack.position, PlaylistTrack.track_id)
        )
    )


def _playlist(db: Session, ctx: StepContext, *, lock: bool = False) -> Playlist:
    stmt = select(Playlist).where(
        Playlist.workspace_id == ctx.workspace_id, Playlist.id == ctx.playlist_id
    )
    return db.scalars(stmt.with_for_update() if lock else stmt).one()


def propose(ctx: StepContext, provider: PlannerProvider) -> dict:
    with ctx.sessions() as db:
        if titles_without_length(db, ctx.workspace_id, ctx.playlist_id):
            raise PermanentStepError(NEEDS_LENGTHS)
        playlist = _playlist(db, ctx)
        brief = Brief(
            name=playlist.name,
            description=playlist.description,
            genres=tuple(playlist.genres),
            mood=playlist.mood,
            target_seconds=playlist.target_duration_minutes * 60,
        )
        library = [
            _plan_track(t)
            for t in db.scalars(
                select(Track)
                .where(
                    Track.workspace_id == ctx.workspace_id,
                    Track.removed_at.is_(None),
                    Track.rights_status != RightsStatus.REJECTED.value,
                    Track.duration_seconds.is_not(None),  # a plan has to add up
                )
                .order_by(Track.created_at, Track.id)
            )
        ]
        current = [_plan_track(t) for t in _current(db, ctx)]
    if not library:
        raise PermanentStepError(
            "Your library has no tracks to plan with. Add tracks with a length first."
        )

    # No transaction stays open during the provider's call: it can take minutes.
    highest = provider.highest_cost_aud(brief, library)
    reserve(ctx, highest)
    try:
        draft = provider.draft(brief, library)
    except StepError as exc:
        settle(ctx, highest, exc.cost_aud, exc.reply)
        raise
    settle(ctx, highest, draft.cost_aud, draft.reply)

    if problem := plan_problem(draft.track_ids, library):
        raise StepError(problem)
    return plan_output(
        brief=brief,
        library=library,
        current=current,
        track_ids=draft.track_ids,
        summary=draft.summary,
        provider=provider.name,
    )


def apply(ctx: StepContext) -> dict:
    """Replace the playlist's tracks with the approved plan, in one transaction."""
    with ctx.sessions.begin() as db:
        job, _ = lock_owned(db, ctx)
        plan = _approved_plan(job.stages)
        planned = [t["id"] for t in plan["tracks"]]

        _playlist(db, ctx, lock=True)
        now = [str(t.id) for t in _current(db, ctx)]
        if now == planned:
            return {"tracks": len(planned)}  # an earlier attempt already applied it
        if now != plan["previous_track_ids"]:
            raise PermanentStepError(
                "The playlist changed after this plan was made, so it was not applied. "
                "Start a new plan."
            )
        usable = {
            str(i)
            for i in db.scalars(
                select(Track.id)
                .where(
                    Track.workspace_id == ctx.workspace_id,
                    Track.id.in_(planned),
                    Track.removed_at.is_(None),
                    Track.rights_status != RightsStatus.REJECTED.value,
                )
                .order_by(Track.id)  # always the same order, so two locks cannot deadlock
                .with_for_update(read=True)  # none can be removed while the plan is applied
            )
        }
        if set(planned) - usable:
            raise PermanentStepError(
                "A track in this plan was rejected or removed, so the plan was not applied. "
                "Start a new plan."
            )

        links = {
            str(link.track_id): link
            for link in db.scalars(
                select(PlaylistTrack).where(
                    PlaylistTrack.workspace_id == ctx.workspace_id,
                    PlaylistTrack.playlist_id == ctx.playlist_id,
                )
            )
        }
        db.execute(
            delete(PlaylistTrack)
            .where(
                PlaylistTrack.workspace_id == ctx.workspace_id,
                PlaylistTrack.playlist_id == ctx.playlist_id,
                PlaylistTrack.track_id.not_in(planned),
            )
            .execution_options(synchronize_session=False)
        )
        for position, track_id in enumerate(planned, start=1):
            if track_id in links:
                links[track_id].position = position
            else:
                db.add(
                    PlaylistTrack(
                        workspace_id=ctx.workspace_id,
                        playlist_id=ctx.playlist_id,
                        track_id=track_id,
                        position=position,
                    )
                )
    return {"tracks": len(planned)}


def _approved_plan(stages: list[JobStage]) -> dict:
    return next(s.output for s in stages if s.stage == "plan" and s.status == "COMPLETED")
