import uuid
from decimal import Decimal

import pytest
from ams_core.enums import SourceType
from ams_db.models import AgentRun, Playlist, PlaylistTrack, ProductionJob, Track, Workspace
from sqlalchemy import select, text

from ams_worker.errors import AgentReply, StepError
from ams_worker.handlers import make_handlers
from ams_worker.providers import Draft, FakePlanner
from ams_worker.runner import Runner


class Stub:
    """A paid provider whose answers and prices the test chooses."""

    name = "stub"

    def __init__(self, *answers, highest="0", real="0"):
        self.answers, self.highest, self.real, self.calls = list(answers), highest, real, 0
        self.reply = None

    def highest_cost_aud(self, brief, library):
        return Decimal(self.highest)

    def draft(self, brief, library):
        self.calls += 1
        answer = self.answers.pop(0)
        if isinstance(answer, Exception):
            raise answer
        return Draft(
            [str(i) for i in answer], "Because.", self.real and Decimal(self.real), self.reply
        )


@pytest.fixture
def world(sessions):
    """A playlist of 30 minutes holding Zed, in a small library."""

    class World:
        user = uuid.uuid4()

        def job(self, cap="0.50"):
            with sessions.begin() as db:
                job = ProductionJob(
                    workspace_id=self.workspace,
                    playlist_id=self.playlist,
                    kind="PLAYLIST_PLAN",
                    idempotency_key=str(uuid.uuid4()),
                    cost_cap_aud=Decimal(cap),
                    requested_by="user@example.com",
                    requested_by_id=self.user,
                )
                db.add(job)
                db.flush()
                return job.id

        def tracks(self):
            with sessions() as db:
                rows = db.execute(
                    select(PlaylistTrack.position, Track.title)
                    .join(Track, Track.id == PlaylistTrack.track_id)
                    .where(PlaylistTrack.playlist_id == self.playlist)
                    .order_by(PlaylistTrack.position)
                )
                return [tuple(row) for row in rows]

        def set_status(self, title, status):
            with sessions.begin() as db:
                db.get(Track, self.ids[title]).rights_status = status

        def add(self, title):
            with sessions.begin() as db:
                db.add(
                    PlaylistTrack(
                        workspace_id=self.workspace,
                        playlist_id=self.playlist,
                        track_id=self.ids[title],
                        position=9,
                    )
                )

    world = World()
    with sessions.begin() as db:
        mine, other = (Workspace(name=n, created_by=world.user) for n in ("Mine", "Other"))
        db.add_all([mine, other])
        db.flush()
        playlist = Playlist(
            workspace_id=mine.id, name="Night", genres=["lofi"], target_duration_minutes=30
        )

        def track(title, status, seconds, workspace=mine):
            return Track(
                workspace_id=workspace.id,
                title=title,
                source_type=SourceType.AI_GENERATED.value,
                duration_seconds=seconds,
                rights_status=status,
            )

        tracks = [
            track("Alpha", "PENDING", 300),
            track("Beta", "APPROVED", 1700),
            track("Gamma", "REJECTED", 400),
            track("Zed", "APPROVED", 200),
            track("Unmeasured", "APPROVED", None),
            track("Foreign", "APPROVED", 400, other),
        ]
        db.add_all([playlist, *tracks])
        db.flush()
        world.workspace, world.playlist = mine.id, playlist.id
        world.ids = {t.title: t.id for t in tracks}
    world.add("Zed")
    return world


@pytest.fixture
def run(sessions):
    def _run(job_id, provider=None, max_retries=0):
        handlers = make_handlers(provider or FakePlanner())
        Runner(sessions, handlers, lease_seconds=30, max_retries=max_retries).run(job_id)

    return _run


def _cost(job):
    return [s.cost_aud for s in job.stages]


def test_a_plan_changes_nothing_until_it_is_approved(world, run, load, approve):
    job_id = world.job()
    run(job_id)
    job = load(job_id)
    assert job.status == "PENDING_REVIEW"
    plan = job.stages[0].output
    # Approved tracks come first. Rejected, unmeasured and other workspaces' tracks are left out.
    assert [t["title"] for t in plan["tracks"]] == ["Beta", "Zed"]
    assert [t["is_new"] for t in plan["tracks"]] == [True, False]
    assert (plan["provider"], plan["known_seconds"], plan["target_seconds"]) == ("fake", 1900, 1800)
    assert _cost(job) == [0]
    assert world.tracks() == [(9, "Zed")]

    approve(job_id)
    run(job_id)
    assert load(job_id).status == "COMPLETED"
    assert world.tracks() == [(1, "Beta"), (2, "Zed")]


def test_applying_removes_tracks_that_are_not_in_the_plan(world, run, load, approve):
    job_id = world.job()
    run(job_id, Stub([world.ids["Alpha"]]))
    assert [t["title"] for t in load(job_id).stages[0].output["removed"]] == ["Zed"]
    approve(job_id)
    run(job_id)
    assert world.tracks() == [(1, "Alpha")]


def test_applying_twice_is_harmless(world, run, load, approve, sessions):
    job_id = world.job()
    run(job_id)
    approve(job_id)
    handlers = make_handlers(FakePlanner())
    apply = handlers["PLAYLIST_PLAN", "apply"]

    def applied_then_crashed(ctx):
        apply(ctx)
        raise RuntimeError("crash")

    handlers["PLAYLIST_PLAN", "apply"] = applied_then_crashed
    Runner(sessions, handlers, lease_seconds=30, max_retries=1).run(job_id)
    assert load(job_id).status == "PROCESSING"
    run(job_id, max_retries=1)
    assert load(job_id).status == "COMPLETED"
    assert world.tracks() == [(1, "Beta"), (2, "Zed")]


@pytest.mark.parametrize(
    ("change", "words"),
    [
        (lambda w: w.add("Alpha"), "playlist changed"),
        (lambda w: w.set_status("Beta", "REJECTED"), "was rejected"),
    ],
)
def test_a_plan_that_no_longer_fits_is_not_applied(world, run, load, approve, change, words):
    job_id = world.job()
    run(job_id)
    change(world)
    before = world.tracks()
    approve(job_id)
    run(job_id, max_retries=3)
    job = load(job_id)
    assert job.status == "FAILED"
    assert words in job.error
    assert [s.stage for s in job.stages] == ["plan", "review", "apply"]  # not tried again
    assert world.tracks() == before


@pytest.mark.parametrize("bad", ["Gamma", "Foreign", "Unmeasured", None, "twice"])
def test_a_bad_answer_never_reaches_review(world, run, load, bad):
    ids = world.ids
    answers = {None: [], "twice": [ids["Zed"], ids["Zed"]]}
    answer = answers[bad] if bad in answers else [ids[bad]]
    provider = Stub(answer, [ids["Beta"]])
    job_id = world.job()
    run(job_id, provider, max_retries=1)
    job = load(job_id)
    assert (job.status, job.stages[0].status) == ("PROCESSING", "FAILED")
    assert job.stages[0].error.startswith("The planner")
    run(job_id, provider, max_retries=1)  # a second answer may be better
    assert load(job_id).status == "PENDING_REVIEW"


def test_an_empty_library_is_explained(world, run, load):
    for title in ("Alpha", "Beta", "Zed"):
        world.set_status(title, "REJECTED")
    job_id = world.job()
    run(job_id, max_retries=3)
    job = load(job_id)
    assert job.status == "FAILED"
    assert "no tracks" in job.error
    assert len(job.stages) == 1


def test_a_call_that_could_pass_the_cap_is_never_made(world, run, load):
    provider = Stub([world.ids["Beta"]], highest="0.51")
    job_id = world.job()
    run(job_id, provider, max_retries=3)
    job = load(job_id)
    assert (job.status, provider.calls, _cost(job)) == ("FAILED", 0, [0])
    assert "spending cap of A$0.50" in job.error


def test_the_real_cost_replaces_the_reserved_one(world, run, load):
    job_id = world.job()
    run(job_id, Stub([world.ids["Beta"]], highest="0.40", real="0.12"))
    assert _cost(load(job_id)) == [Decimal("0.12")]


def test_a_call_with_an_unknown_result_counts_in_full(world, run, load):
    """The provider may have charged for a call that failed, so a retry must not assume otherwise."""
    provider = Stub(TimeoutError(), [world.ids["Beta"]], highest="0.30")
    job_id = world.job()
    for _ in range(2):
        run(job_id, provider, max_retries=3)
    job = load(job_id)
    assert (job.status, provider.calls) == ("FAILED", 1)
    assert _cost(job) == [Decimal("0.30"), 0]


def test_cancelling_during_apply_leaves_the_playlist_alone(
    world, run, load, approve, person_moves, sessions
):
    job_id = world.job()
    run(job_id)
    approve(job_id)
    handlers = make_handlers(FakePlanner())
    apply = handlers["PLAYLIST_PLAN", "apply"]

    def cancelled_first(ctx):
        person_moves(job_id, "CANCELLED")
        return apply(ctx)

    handlers["PLAYLIST_PLAN", "apply"] = cancelled_first
    Runner(sessions, handlers, lease_seconds=30, max_retries=0).run(job_id)
    assert load(job_id).status == "CANCELLED"
    assert world.tracks() == [(9, "Zed")]


def test_an_unmeasured_track_in_the_playlist_stops_the_plan(world, run, load):
    """The API refuses this too, but a track can be added after the job was saved."""
    world.add("Unmeasured")
    job_id = world.job()
    run(job_id, max_retries=3)
    job = load(job_id)
    assert (job.status, len(job.stages)) == ("FAILED", 1)
    assert "Add a length" in job.error


def test_every_reply_is_kept_even_a_useless_one(world, run, load, sessions):
    reply = AgentReply("qwen", [{"role": "user", "content": "Plan"}], "Sorry\x00", 10, 20)
    provider = Stub(
        StepError("The AI's plan was cut off.", cost_aud=Decimal("0.05"), reply=reply),
        highest="0.20",
    )
    job_id = world.job()
    run(job_id, provider, max_retries=1)
    job = load(job_id)
    assert (_cost(job), job.stages[0].error) == ([Decimal("0.05")], "The AI's plan was cut off.")
    with sessions() as db:
        (kept,) = db.scalars(select(AgentRun))
    assert (kept.job_id, kept.stage, kept.attempt) == (job_id, "plan", 1)
    assert (kept.answer, kept.output_tokens, kept.cost_aud) == ("Sorry", 20, Decimal("0.05"))


def test_a_cost_the_provider_did_not_report_counts_in_full(world, run, load):
    provider = Stub([world.ids["Beta"]], highest="0.20")
    provider.real = None
    job_id = world.job()
    run(job_id, provider)
    assert _cost(load(job_id)) == [Decimal("0.20")]


def test_a_paid_plan_survives_when_its_record_cannot_be_saved(world, run, load):
    provider = Stub([world.ids["Beta"]], highest="0.20", real="0.05")
    provider.reply = AgentReply("too long for its column" * 20, [], "ok", 10, 20)
    job_id = world.job()
    run(job_id, provider, max_retries=3)
    job = load(job_id)
    assert (job.status, provider.calls, _cost(job)) == ("PENDING_REVIEW", 1, [Decimal("0.05")])


def test_nothing_is_bought_before_the_database_is_migrated(world, run, load, engine):
    provider = Stub([world.ids["Beta"]], highest="0.20")
    job_id = world.job()
    with engine.begin() as conn:
        conn.execute(text("alter table agent_runs rename to agent_runs_hidden"))
    try:
        run(job_id, provider, max_retries=3)
    finally:
        with engine.begin() as conn:
            conn.execute(text("alter table agent_runs_hidden rename to agent_runs"))
    job = load(job_id)
    assert (job.status, provider.calls, _cost(job)) == ("FAILED", 0, [Decimal(0)])
    assert "pnpm db:migrate" in job.error


def test_a_removed_track_is_never_planned_or_applied(world, run, load, sessions, approve):
    def remove(title):
        with sessions.begin() as db:
            track = db.get(Track, world.ids[title])
            track.removed_at, track.removed_by = track.created_at, "ana@example.com"
            track.removed_by_id, track.removal_reason = uuid.uuid4(), "COPYRIGHT"

    remove("Alpha")
    job_id = world.job()
    run(job_id)
    planned = [t["id"] for t in load(job_id).stages[0].output["tracks"]]
    assert planned and str(world.ids["Alpha"]) not in planned

    remove("Beta")
    approve(job_id)
    run(job_id)
    job = load(job_id)
    assert job.status == "FAILED"
    assert "rejected or removed" in job.error
