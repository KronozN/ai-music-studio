import re
import uuid

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError

from app.main import app

API = "/api/v1"
PLAYLIST = {"name": "Autumn focus", "genres": ["Lo-fi"], "target_duration_minutes": 45}
TRACK = {"title": "Quiet morning", "source_type": "AI_GENERATED"}
LICENCE = {
    "basis": "OWNED",
    "commercial_use_allowed": True,
    "youtube_use_allowed": True,
    "terms_ref": "Owned outright",
}
PUBLIC_PATHS = {f"{API}/health/live", f"{API}/health/ready"}


def create_playlist(c: TestClient) -> str:
    response = c.post(f"{API}/playlists", json=PLAYLIST)
    assert response.status_code == 201, response.text
    return response.json()["id"]


def create_track(c: TestClient) -> str:
    response = c.post(f"{API}/tracks", json=TRACK)
    assert response.status_code == 201, response.text
    return response.json()["id"]


# ---------- every route is protected ----------
def _all_operations():
    for path, item in app.openapi()["paths"].items():
        if path in PUBLIC_PATHS:
            continue
        for method in item:
            if method in {"get", "post", "put", "patch", "delete"}:
                yield method.upper(), path


@pytest.mark.parametrize("method,path", sorted(_all_operations()))
def test_every_route_requires_authentication(client, method, path):
    url = re.sub(r"\{[^}]+\}", str(uuid.uuid4()), path)
    assert TestClient(app).request(method, url).status_code == 401


# ---------- API level isolation ----------
def test_lists_only_contain_the_callers_own_data(client, make_client):
    other = make_client()
    create_playlist(client)
    create_track(client)
    assert other.get(f"{API}/playlists").json() == []
    assert other.get(f"{API}/tracks").json() == []
    assert len(client.get(f"{API}/playlists").json()) == 1
    assert len(client.get(f"{API}/tracks").json()) == 1


def test_other_users_cannot_touch_a_track(client, make_client):
    intruder = make_client()
    track_id = create_track(client)
    attempts = [
        intruder.get(f"{API}/tracks/{track_id}"),
        intruder.put(f"{API}/tracks/{track_id}/licences/COMPOSITION", json=LICENCE),
        intruder.post(
            f"{API}/tracks/{track_id}/evidence",
            json={"kind": "OTHER", "description": "d", "reference": "r", "applies_to": "BOTH"},
        ),
        intruder.post(f"{API}/tracks/{track_id}/rights/submit"),
        intruder.post(f"{API}/tracks/{track_id}/rights/decision", json={"decision": "APPROVED"}),
        intruder.post(f"{API}/tracks/{track_id}/rights/revoke", json={"reason": "x"}),
    ]
    assert [r.status_code for r in attempts] == [404] * 6

    events = client.get(f"{API}/tracks/{track_id}").json()["events"]
    assert [e["event"] for e in events] == ["CREATED"]  # nothing was changed


def test_other_users_cannot_use_a_playlist(client, make_client):
    intruder = make_client()
    playlist_id = create_playlist(client)
    own_track = create_track(intruder)
    attempts = [
        intruder.get(f"{API}/playlists/{playlist_id}"),
        intruder.get(f"{API}/playlists/{playlist_id}/tracks"),
        intruder.post(f"{API}/playlists/{playlist_id}/tracks", json={"track_id": own_track}),
        intruder.delete(f"{API}/playlists/{playlist_id}/tracks/{own_track}"),
        intruder.get(f"{API}/playlists/{playlist_id}/render-readiness"),
        intruder.post(
            f"{API}/playlists/{playlist_id}/render-requests", json={"render_type": "PREVIEW"}
        ),
        intruder.get(f"{API}/playlists/{playlist_id}/render-requests"),
    ]
    assert [r.status_code for r in attempts] == [404] * 7


def test_cannot_add_another_users_track_to_your_own_playlist(client, make_client):
    other = make_client()
    foreign_track = create_track(client)
    own_playlist = create_playlist(other)
    response = other.post(
        f"{API}/playlists/{own_playlist}/tracks", json={"track_id": foreign_track}
    )
    assert response.status_code == 404


def test_foreign_ids_look_exactly_like_missing_ones(client, make_client):
    playlist_id = create_playlist(client)
    intruder = make_client()
    foreign = intruder.get(f"{API}/playlists/{playlist_id}")
    missing = intruder.get(f"{API}/playlists/{uuid.uuid4()}")
    assert foreign.status_code == missing.status_code == 404
    assert foreign.json() == missing.json()


# ---------- database level isolation ----------
def _seed_two_workspaces(engine) -> dict[str, uuid.UUID]:
    ids = {k: uuid.uuid4() for k in ("ws_a", "ws_b", "playlist_a", "track_a", "track_b")}
    with engine.begin() as conn:
        for key in ("ws_a", "ws_b"):
            conn.execute(
                text("insert into workspaces (id, name, created_by) values (:id, 'w', :id)"),
                {"id": ids[key]},
            )
        conn.execute(
            text(
                "insert into playlists (id, workspace_id, name, genres, target_duration_minutes) "
                "values (:id, :ws, 'p', to_jsonb(array['x']), 45)"
            ),
            {"id": ids["playlist_a"], "ws": ids["ws_a"]},
        )
        for track, ws in (("track_a", "ws_a"), ("track_b", "ws_b")):
            conn.execute(
                text(
                    "insert into tracks (id, workspace_id, title, source_type) "
                    "values (:id, :ws, 't', 'AI_GENERATED')"
                ),
                {"id": ids[track], "ws": ids[ws]},
            )
    return ids


LINK = text(
    "insert into playlist_tracks (workspace_id, playlist_id, track_id, position) "
    "values (:ws, :playlist, :track, 1)"
)


def test_database_accepts_a_link_inside_one_workspace(client, engine):
    ids = _seed_two_workspaces(engine)
    with engine.begin() as conn:
        conn.execute(
            LINK, {"ws": ids["ws_a"], "playlist": ids["playlist_a"], "track": ids["track_a"]}
        )


def test_database_rejects_a_link_across_workspaces(client, engine):
    ids = _seed_two_workspaces(engine)
    with pytest.raises(IntegrityError), engine.begin() as conn:
        conn.execute(
            LINK, {"ws": ids["ws_a"], "playlist": ids["playlist_a"], "track": ids["track_b"]}
        )


def test_row_level_security_is_enabled_on_every_table(engine):
    with engine.connect() as conn:
        unprotected = (
            conn.execute(
                text(
                    "select c.relname from pg_class c "
                    "join pg_namespace n on n.oid = c.relnamespace "
                    "where n.nspname = 'public' and c.relkind = 'r' and not c.relrowsecurity "
                    "order by c.relname"
                )
            )
            .scalars()
            .all()
        )
    assert unprotected == []


def test_a_role_without_bypass_sees_no_rows(client, engine):
    create_playlist(client)
    with engine.begin() as conn:
        conn.execute(
            text(
                "do $$ begin if not exists (select 1 from pg_roles where rolname = 'rls_probe') "
                "then create role rls_probe nologin; end if; end $$"
            )
        )
        conn.execute(text("grant select on all tables in schema public to rls_probe"))
        assert conn.execute(text("select count(*) from playlists")).scalar_one() == 1
        conn.execute(text("set local role rls_probe"))
        assert conn.execute(text("select count(*) from playlists")).scalar_one() == 0
