import os
import uuid
from pathlib import Path

import psycopg
import pytest
from ams_core.jobs import JobStatus, StageStatus, next_step
from ams_db.jobs import completed_steps, lock_job, move
from ams_db.models import JobStage, Playlist, ProductionJob, Workspace
from ams_db.models.common import utc_now
from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url
from sqlalchemy.orm import sessionmaker

MIGRATIONS = Path(__file__).resolve().parents[3] / "infrastructure" / "migrations"
BASE_URL = make_url(
    os.environ.get(
        "TEST_DATABASE_URL",
        "postgresql+psycopg://ams:ams_dev_password@localhost:5433/ams_test",
    )
)
# A database of its own, so these tests can run at the same time as the API's.
DATABASE = "ams_worker_test"


def _plain(url) -> str:
    return url.set(drivername="postgresql").render_as_string(hide_password=False)


@pytest.fixture(scope="session")
def engine():
    with psycopg.connect(_plain(BASE_URL.set(database="postgres")), autocommit=True) as conn:
        conn.execute(f"drop database if exists {DATABASE} with (force)")
        conn.execute(f"create database {DATABASE}")
    url = BASE_URL.set(database=DATABASE)
    with psycopg.connect(_plain(url)) as conn:
        # 0003 secures the table that the API's migration runner normally creates.
        conn.execute("create table schema_migrations (version text primary key)")
        for path in sorted(MIGRATIONS.glob("[0-9]*.sql")):
            conn.execute(path.read_text(encoding="utf-8"))
    eng = create_engine(url)
    yield eng
    eng.dispose()


@pytest.fixture
def sessions(engine):
    with engine.begin() as conn:
        # Only tests may empty the append-only tables: this skips their triggers.
        conn.execute(text("set local session_replication_role = replica"))
        conn.execute(text("truncate workspaces cascade"))
    return sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)


@pytest.fixture
def new_job(sessions):
    def _new(kind="PIPELINE_CHECK", status="PENDING") -> uuid.UUID:
        user = uuid.uuid4()
        with sessions.begin() as db:
            workspace = Workspace(name="Test", created_by=user)
            db.add(workspace)
            db.flush()
            playlist = Playlist(
                workspace_id=workspace.id, name="Night", genres=[], target_duration_minutes=30
            )
            db.add(playlist)
            db.flush()
            job = ProductionJob(
                workspace_id=workspace.id,
                playlist_id=playlist.id,
                kind=kind,
                status=status,
                idempotency_key=str(uuid.uuid4()),
                cost_cap_aud=0,
                requested_by="user@example.com",
                requested_by_id=user,
            )
            db.add(job)
            db.flush()
            return job.id

    return _new


@pytest.fixture
def load(sessions):
    def _load(job_id) -> ProductionJob:
        with sessions() as db:
            return db.get(ProductionJob, job_id)

    return _load


@pytest.fixture
def approve(sessions):
    """What the API does when a person approves."""

    def _approve(job_id) -> None:
        with sessions.begin() as db:
            job = lock_job(db, job_id)
            move(job, JobStatus.APPROVED, by_person=True)
            db.add(
                JobStage(
                    workspace_id=job.workspace_id,
                    job_id=job.id,
                    stage=next_step(job.kind, completed_steps(job)).name,
                    attempt=1,
                    status=StageStatus.COMPLETED.value,
                    finished_at=utc_now(),
                )
            )

    return _approve


@pytest.fixture
def person_moves(sessions):
    def _move(job_id, status, *, retries=0) -> None:
        with sessions.begin() as db:
            job = lock_job(db, job_id)
            move(job, JobStatus(status), by_person=True)
            job.retries += retries

    return _move
