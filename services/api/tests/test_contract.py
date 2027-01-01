import json
import uuid

from sqlalchemy import text

from app.tools.export_openapi import OUTPUT_PATH, render_schema

API = "/api/v1"
PLAYLIST = {"name": "Autumn focus", "genres": ["Lo-fi"], "target_duration_minutes": 45}


def test_exported_openapi_is_current():
    assert OUTPUT_PATH.exists(), (
        "packages/shared-types/openapi.json is missing. Run: pnpm types:generate"
    )
    assert OUTPUT_PATH.read_text(encoding="utf-8") == render_schema(), (
        "packages/shared-types/openapi.json is stale. Run: pnpm types:generate and commit the result."
    )


def test_render_manifest_is_fully_typed_in_the_schema():
    schemas = json.loads(render_schema())["components"]["schemas"]
    assert set(schemas["ManifestItem"]["properties"]) == {
        "approval_id",
        "approval_event_id",
        "audio_id",
        "duration_ms",
        "gain_db",
        "position",
        "self_approved",
        "title",
        "track_id",
    }
    manifest = schemas["RenderRequestRead"]["properties"]["manifest"]
    assert manifest["items"] == {"$ref": "#/components/schemas/ManifestItem"}


def test_a_manifest_from_before_step_1_6_still_loads(client, engine):
    """Old render requests have no self_approved key. They must still serialise, as 'not recorded'."""
    playlist_id = client.post(f"{API}/playlists", json=PLAYLIST).json()["id"]
    workspace_id = client.get(f"{API}/me").json()["workspace"]["id"]
    legacy = [{"track_id": str(uuid.uuid4()), "title": "Old", "position": 1, "approval_id": None}]
    with engine.begin() as conn:
        conn.execute(
            text(
                "insert into render_requests "
                "(workspace_id, playlist_id, render_type, manifest, requested_by, requested_by_id) "
                "values (:w, :p, 'PREVIEW', cast(:m as jsonb), 'legacy', :u)"
            ),
            {
                "w": workspace_id,
                "p": playlist_id,
                "m": json.dumps(legacy),
                "u": str(uuid.uuid4()),
            },
        )

    response = client.get(f"{API}/playlists/{playlist_id}/render-requests")
    assert response.status_code == 200
    assert response.json()[0]["manifest"][0]["self_approved"] is None
