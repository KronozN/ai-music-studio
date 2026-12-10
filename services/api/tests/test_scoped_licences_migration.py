import uuid
from pathlib import Path

import psycopg
import pytest
from sqlalchemy import text

from app.tools.migrate import to_psycopg_url

BACKFILL = (
    Path(__file__).resolve().parents[3]
    / "infrastructure"
    / "migrations"
    / "0006_backfill_scoped_licences.sql"
)
NIL = "00000000-0000-0000-0000-000000000000"

LEGACY_DDL = [
    (
        "create table track_rights ("
        " track_id uuid primary key references tracks (id), workspace_id uuid not null,"
        " composition_basis text not null default 'UNKNOWN',"
        " recording_basis text not null default 'UNKNOWN',"
        " commercial_use_allowed boolean, youtube_use_allowed boolean,"
        " attribution_required boolean not null default false, attribution_text text,"
        " licence_terms_ref text, licence_expires_on date,"
        " updated_at timestamptz not null default now())"
    ),
    (
        "create table rights_evidence ("
        " id serial primary key, track_id uuid not null references tracks (id),"
        " workspace_id uuid not null, kind text not null, description text not null,"
        " reference text not null, added_by text not null, added_by_id uuid,"
        " created_at timestamptz not null default now())"
    ),
]


@pytest.fixture
def legacy_tables(engine):
    drop = "drop table if exists rights_evidence, track_rights"
    with engine.begin() as conn:
        conn.execute(text(drop))
        for ddl in LEGACY_DDL:
            conn.execute(text(ddl))
    yield
    with engine.begin() as conn:
        conn.execute(text(drop))


def _legacy_track(conn, workspace_id, title, status, composition, recording):
    track_id = str(uuid.uuid4())
    conn.execute(
        text(
            "insert into tracks (id, workspace_id, title, source_type, rights_status, created_at) "
            "values (:id, :w, :title, 'AI_GENERATED', :status, now())"
        ),
        {"id": track_id, "w": workspace_id, "title": title, "status": status},
    )
    conn.execute(
        text(
            "insert into track_rights (track_id, workspace_id, composition_basis, recording_basis, "
            "commercial_use_allowed, youtube_use_allowed, attribution_required, "
            "licence_terms_ref, licence_expires_on, updated_at) "
            "values (:id, :w, :c, :r, true, true, false, 'Provider terms v3', '2030-01-01', now())"
        ),
        {"id": track_id, "w": workspace_id, "c": composition, "r": recording},
    )
    return track_id


def _run_backfill(database_url):
    with psycopg.connect(to_psycopg_url(database_url), autocommit=True) as conn:
        conn.execute(BACKFILL.read_text())


def test_backfill_copies_both_scopes_and_requires_rereview(
    client, engine, database_url, legacy_tables
):
    workspace_id = client.get("/api/v1/me").json()["workspace"]["id"]
    with engine.begin() as conn:
        approved = _legacy_track(
            conn, workspace_id, "Approved", "APPROVED", "LICENSED", "PROVIDER_TERMS"
        )
        pending = _legacy_track(conn, workspace_id, "Pending", "PENDING", "UNKNOWN", "UNKNOWN")
        rejected = _legacy_track(conn, workspace_id, "Rejected", "REJECTED", "LICENSED", "LICENSED")
        conn.execute(
            text(
                "insert into rights_evidence (track_id, workspace_id, kind, description, reference, "
                "added_by, added_by_id, created_at) values "
                "(:id, :w, 'PROVIDER_TERMS_SNAPSHOT', 'Terms capture', 'https://example.com/terms', "
                "'legacy@example.com', :uid, now())"
            ),
            {"id": approved, "w": workspace_id, "uid": str(uuid.uuid4())},
        )

    _run_backfill(database_url)

    with engine.connect() as conn:
        licences = {
            (str(r.track_id), r.scope): r
            for r in conn.execute(
                text("select track_id, scope, basis, terms_ref, valid_until from music_licenses")
            )
        }
        statuses = dict(conn.execute(text("select id::text, rights_status from tracks")).all())
        reset_events = dict(
            conn.execute(
                text(
                    "select track_id::text, count(*) from rights_events "
                    "where event = 'REVIEW_REQUIRED_BY_MIGRATION' group by track_id"
                )
            ).all()
        )
        evidence = conn.execute(
            text("select applies_to, reference, added_by from license_evidence")
        ).all()

    assert len(licences) == 6  # three tracks, two scopes each
    assert licences[(approved, "COMPOSITION")].basis == "LICENSED"
    assert licences[(approved, "RECORDING")].basis == "PROVIDER_TERMS"
    assert licences[(approved, "RECORDING")].terms_ref == "Provider terms v3"
    assert str(licences[(approved, "RECORDING")].valid_until) == "2030-01-01"

    assert "APPROVED" not in statuses.values()
    assert statuses[approved] == "PENDING_REVIEW"
    assert statuses[pending] == "PENDING"
    assert statuses[rejected] == "REJECTED"
    assert reset_events == {approved: 1}

    assert [tuple(row) for row in evidence] == [
        ("BOTH", "https://example.com/terms", "legacy@example.com")
    ]
