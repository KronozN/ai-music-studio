import hashlib

import pytest
from ams_core.evidence_files import MAX_BYTES
from ams_db.models.track import LicenseEvidence
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.api.deps import get_evidence_storage
from app.core.config import settings
from app.main import app
from app.services.storage import StorageError

READ_ONLY_ROLE = "VIEWER"  # can read, cannot edit: adjust to your role names
PDF = b"%PDF-1.7\n" + b"x" * 64
FORM = {"applies_to": "BOTH", "kind": "LICENCE_DOCUMENT", "description": "Signed licence"}


@pytest.fixture
def track_id(client):
    created = client.post("/api/v1/tracks", json={"title": "T", "source_type": "AI_GENERATED"})
    assert created.status_code == 201
    return created.json()["id"]


def _upload(client, track_id, content=PDF, name="licence.pdf", ctype="application/pdf", **extra):
    return client.post(
        f"/api/v1/tracks/{track_id}/evidence/files",
        data={**FORM, **extra},
        files={"file": (name, content, ctype)},
    )


def _uploaded(client, track_id, **kwargs):
    response = _upload(client, track_id, **kwargs)
    assert response.status_code == 201
    return response.json()["evidence"][-1]["id"]


def _file_url(track_id, evidence_id):
    return f"/api/v1/tracks/{track_id}/evidence/{evidence_id}/file"


def test_upload_stores_the_file_and_records_its_metadata(client, track_id, storage):
    workspace_id = client.get("/api/v1/me").json()["workspace"]["id"]

    response = _upload(client, track_id)

    assert response.status_code == 201
    [item] = response.json()["evidence"]
    assert item["file_name"] == "licence.pdf"
    assert item["content_type"] == "application/pdf"
    assert item["size_bytes"] == len(PDF)
    assert item["sha256"] == hashlib.sha256(PDF).hexdigest()
    assert item["reference"] is None
    assert "storage_path" not in item
    [(path, (stored, content_type))] = storage.objects.items()
    assert path.startswith(f"evidence/{workspace_id}/{track_id}/") and path.endswith(".pdf")
    assert stored == PDF and content_type == "application/pdf"


def test_an_upload_can_also_carry_a_link(client, track_id):
    response = _upload(client, track_id, reference="https://example.com/licence")
    assert response.json()["evidence"][0]["reference"] == "https://example.com/licence"


def test_an_unsafe_link_is_refused_and_nothing_is_stored(client, track_id, storage):
    response = _upload(client, track_id, reference="javascript:alert(1)")
    assert response.status_code == 422
    assert storage.objects == {}


@pytest.mark.parametrize(
    ("content", "expected"),
    [(b"\x00\x01\x02\x03", "Only PDF"), (b"%PDF-" + b"0" * MAX_BYTES, "10 MB")],
)
def test_bad_files_are_refused_with_a_clear_message(client, track_id, storage, content, expected):
    response = _upload(client, track_id, content=content)
    assert response.status_code == 422
    assert expected in response.json()["detail"]
    assert storage.objects == {}


def test_a_missing_file_is_refused(client, track_id):
    response = client.post(f"/api/v1/tracks/{track_id}/evidence/files", data=FORM)
    assert response.status_code == 422


def test_a_read_only_member_cannot_upload(add_member, track_id, storage):
    viewer = add_member(READ_ONLY_ROLE)
    assert _upload(viewer, track_id).status_code == 403
    assert storage.objects == {}


def test_another_workspace_cannot_upload_to_the_track(make_client, track_id, storage):
    assert _upload(make_client(), track_id).status_code == 404
    assert storage.objects == {}


def test_a_put_that_fails_midway_leaves_no_object(client, track_id, storage):
    """The store may keep the object even though the call reported failure
    (for example a timeout after it was written). The upload must remove it."""
    real_put = storage.put

    def put_then_fail(*args, **kwargs):
        real_put(*args, **kwargs)
        raise StorageError("timed out after the object was written")

    storage.put = put_then_fail

    response = _upload(client, track_id)

    assert response.status_code == 503
    assert not storage.objects


def test_cleanup_still_runs_when_the_rollback_itself_fails(client, track_id, storage, monkeypatch):
    """If the save fails and db.rollback() then raises too, the stored file must
    still be removed, and the caller must see the save error, not the rollback's."""

    def failing_log(*args, **kwargs):
        raise ValueError("db boom")

    def failing_rollback(self):
        raise RuntimeError("rollback failed")

    monkeypatch.setattr("app.services.rights._log", failing_log)
    monkeypatch.setattr(Session, "rollback", failing_rollback)

    with pytest.raises(ValueError) as exc_info:
        _upload(client, track_id)
    assert "db boom" in str(exc_info.value)
    assert "rollback failed" not in str(exc_info.value).lower()
    assert not storage.objects


@pytest.mark.parametrize("rollback_fails", [False, True])
def test_a_lost_commit_reply_never_deletes_a_saved_file(
    client, track_id, storage, monkeypatch, rollback_fails
):
    """The database can commit and then lose the connection before replying. The row
    exists, so its file must be kept, whether or not the rollback also fails."""
    real_commit = Session.commit

    def commit_then_lose_the_reply(self):
        real_commit(self)
        if storage.objects:  # only the commit that follows the upload
            raise RuntimeError("connection lost")

    def failing_rollback(self):
        raise RuntimeError("rollback failed")

    with monkeypatch.context() as patch:
        patch.setattr(Session, "commit", commit_then_lose_the_reply)
        if rollback_fails:
            patch.setattr(Session, "rollback", failing_rollback)
        with pytest.raises(RuntimeError, match="connection lost"):
            _upload(client, track_id)

    assert storage.deleted == []
    [item] = client.get(f"/api/v1/tracks/{track_id}").json()["evidence"]
    assert client.get(_file_url(track_id, item["id"])).content == PDF


def test_a_rejected_insert_removes_the_stored_file(client, track_id, storage, monkeypatch):
    """A row the database refuses fails before the commit, so removing the file is safe."""
    monkeypatch.setattr("app.services.rights.LicenseEvidence", _evidence_without_a_description)
    with pytest.raises(IntegrityError):
        _upload(client, track_id)
    assert storage.objects == {}
    assert len(storage.deleted) == 1


def _evidence_without_a_description(**fields):
    return LicenseEvidence(**{**fields, "description": None})


def test_a_storage_failure_stores_nothing_and_reports_503(client, track_id, storage):
    storage.fail_put = True
    assert _upload(client, track_id).status_code == 503
    assert client.get(f"/api/v1/tracks/{track_id}").json()["evidence"] == []


def test_a_database_failure_removes_the_stored_file(client, track_id, storage, monkeypatch):
    def boom(*args, **kwargs):
        raise RuntimeError("database went away")

    monkeypatch.setattr("app.services.rights._log", boom)
    with pytest.raises(RuntimeError):
        _upload(client, track_id)
    assert storage.objects == {}
    assert len(storage.deleted) == 1
    assert client.get(f"/api/v1/tracks/{track_id}").json()["evidence"] == []


def test_missing_storage_configuration_reports_503(client, track_id, monkeypatch):
    app.dependency_overrides.pop(get_evidence_storage, None)
    monkeypatch.setattr(settings, "supabase_url", None)
    response = _upload(client, track_id)
    assert response.status_code == 503
    assert "not configured" in response.json()["detail"]


def test_download_returns_the_file_as_a_safe_attachment(client, track_id):
    evidence_id = _uploaded(client, track_id)
    response = client.get(_file_url(track_id, evidence_id))
    assert response.status_code == 200
    assert response.content == PDF
    assert response.headers["content-type"] == "application/pdf"
    assert response.headers["content-disposition"].startswith("attachment;")
    assert response.headers["x-content-type-options"] == "nosniff"
    assert response.headers["cache-control"] == "private, no-store"


def test_the_download_name_is_encoded(client, track_id):
    evidence_id = _uploaded(client, track_id, name="terms v2 (final).pdf")
    disposition = client.get(_file_url(track_id, evidence_id)).headers["content-disposition"]
    assert "filename*=UTF-8''terms%20v2%20%28final%29.pdf" in disposition


def test_link_only_evidence_has_no_file(client, track_id):
    created = client.post(
        f"/api/v1/tracks/{track_id}/evidence", json={**FORM, "reference": "https://example.com/x"}
    )
    evidence_id = created.json()["evidence"][0]["id"]
    assert client.get(_file_url(track_id, evidence_id)).status_code == 404


def test_unknown_evidence_is_404(client, track_id):
    assert client.get(_file_url(track_id, 9999)).status_code == 404


def test_another_workspace_cannot_download(client, make_client, track_id):
    evidence_id = _uploaded(client, track_id)
    assert make_client().get(_file_url(track_id, evidence_id)).status_code == 404


def test_a_read_only_member_can_download(client, add_member, track_id):
    evidence_id = _uploaded(client, track_id)
    assert add_member(READ_ONLY_ROLE).get(_file_url(track_id, evidence_id)).status_code == 200


def test_a_storage_failure_on_download_reports_503(client, track_id, storage):
    evidence_id = _uploaded(client, track_id)
    storage.fail_get = True
    assert client.get(_file_url(track_id, evidence_id)).status_code == 503
