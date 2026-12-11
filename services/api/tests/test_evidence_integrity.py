import uuid

import psycopg.errors as pg
import pytest
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError

WITH_FILE = (
    "insert into license_evidence (track_id, workspace_id, applies_to, kind, description, "
    "reference, storage_path, file_name, content_type, size_bytes, sha256, added_by, "
    "added_by_id) values (:t, :w, 'BOTH', 'LICENCE_DOCUMENT', 'x', :ref, :path, :name, "
    ":ctype, :size, :sha, 'tester', :uid)"
)
PLAIN = (
    "insert into license_evidence (track_id, workspace_id, applies_to, kind, description, "
    "reference, added_by, added_by_id) values (:t, :w, 'BOTH', 'LICENCE_DOCUMENT', 'x', "
    "'https://example.com/licence', 'tester', :uid)"
)
APPROVAL = (
    "insert into approvals (track_id, workspace_id, decision, decided_by, decided_by_id, "
    "comments, self_approved) values (:t, :w, 'APPROVED', 'tester', :uid, null, false)"
)
FILE = {
    "path": "evidence/w/t/f.pdf",
    "name": "licence.pdf",
    "ctype": "application/pdf",
    "size": 10,
    "sha": "a" * 64,
}


@pytest.fixture
def track(client):
    workspace_id = client.get("/api/v1/me").json()["workspace"]["id"]
    created = client.post("/api/v1/tracks", json={"title": "T", "source_type": "AI_GENERATED"})
    assert created.status_code == 201
    return workspace_id, created.json()["id"]


def _params(track, **overrides):
    workspace_id, track_id = track
    values = {
        "t": track_id,
        "w": workspace_id,
        "uid": str(uuid.uuid4()),
        "ref": None,
        "path": None,
        "name": None,
        "ctype": None,
        "size": None,
        "sha": None,
    }
    values.update(overrides)
    return values


def _basic(track):
    workspace_id, track_id = track
    return {"t": track_id, "w": workspace_id, "uid": str(uuid.uuid4())}


def _refuses(engine, error, constraint, sql, params):
    with pytest.raises(DBAPIError) as caught, engine.begin() as conn:
        conn.execute(text(sql), params)
    assert isinstance(caught.value.orig, error)
    assert caught.value.orig.diag.constraint_name == constraint


def test_a_link_only_row_and_a_file_only_row_are_both_accepted(engine, track):
    with engine.begin() as conn:
        conn.execute(text(WITH_FILE), _params(track, ref="https://example.com/licence"))
        conn.execute(text(WITH_FILE), _params(track, **FILE))


def test_a_row_needs_a_link_or_a_file(engine, track):
    _refuses(engine, pg.CheckViolation, "license_evidence_proof_chk", WITH_FILE, _params(track))


def test_file_columns_are_all_or_none(engine, track):
    params = _params(track, ref="https://example.com/x", path="evidence/w/t/g.pdf")
    _refuses(engine, pg.CheckViolation, "license_evidence_file_cols_chk", WITH_FILE, params)


def test_only_known_content_types_are_stored(engine, track):
    params = _params(track, **{**FILE, "ctype": "text/html"})
    _refuses(engine, pg.CheckViolation, "license_evidence_content_type_chk", WITH_FILE, params)


@pytest.mark.parametrize("size", [0, 10_485_761])
def test_file_size_must_be_within_the_limit(engine, track, size):
    params = _params(track, **{**FILE, "size": size})
    _refuses(engine, pg.CheckViolation, "license_evidence_size_chk", WITH_FILE, params)


def test_sha256_must_be_64_hex_characters(engine, track):
    params = _params(track, **{**FILE, "sha": "z" * 64})
    _refuses(engine, pg.CheckViolation, "license_evidence_sha256_chk", WITH_FILE, params)


def test_a_storage_path_can_only_be_used_once(engine, track):
    with engine.begin() as conn:
        conn.execute(text(WITH_FILE), _params(track, **FILE))
    _refuses(
        engine,
        pg.UniqueViolation,
        "ux_license_evidence_storage_path",
        WITH_FILE,
        _params(track, **FILE),
    )


@pytest.mark.parametrize(
    "sql", ["update license_evidence set description = 'changed'", "delete from license_evidence"]
)
def test_evidence_rows_cannot_be_changed_or_removed(engine, track, sql):
    with engine.begin() as conn:
        conn.execute(text(PLAIN), _basic(track))
    with pytest.raises(DBAPIError) as caught, engine.begin() as conn:
        conn.execute(text(sql))
    assert isinstance(caught.value.orig, pg.RaiseException)


@pytest.mark.parametrize(
    "sql", ["update approvals set comments = 'changed'", "delete from approvals"]
)
def test_approvals_cannot_be_changed_or_removed(engine, track, sql):
    with engine.begin() as conn:
        conn.execute(text(APPROVAL), _basic(track))
    with pytest.raises(DBAPIError) as caught, engine.begin() as conn:
        conn.execute(text(sql))
    assert isinstance(caught.value.orig, pg.RaiseException)
