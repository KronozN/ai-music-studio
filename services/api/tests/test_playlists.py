import pytest

PREFIX = "/api/v1"


def valid(**overrides):
    return {
        "name": "Autumn focus",
        "genres": ["Lo-fi", "Ambient"],
        "target_duration_minutes": 45,
        **overrides,
    }


def test_liveness(client):
    assert client.get(f"{PREFIX}/health/live").json() == {"status": "alive"}


def test_readiness_checks_database(client):
    assert client.get(f"{PREFIX}/health/ready").status_code == 200


def test_create_then_list_and_get(client):
    created = client.post(f"{PREFIX}/playlists", json=valid())
    assert created.status_code == 201
    playlist_id = created.json()["id"]

    listed = client.get(f"{PREFIX}/playlists").json()
    assert [p["id"] for p in listed] == [playlist_id]
    assert client.get(f"{PREFIX}/playlists/{playlist_id}").status_code == 200


@pytest.mark.parametrize(
    "bad",
    [
        {"target_duration_minutes": 10},
        {"target_duration_minutes": 120},
        {"genres": []},
        {"genres": ["  "]},
        {"name": "x"},
    ],
)
def test_invalid_payloads_rejected(client, bad):
    assert client.post(f"{PREFIX}/playlists", json=valid(**bad)).status_code == 422


def test_unknown_playlist_is_404(client):
    missing = "00000000-0000-0000-0000-000000000000"
    assert client.get(f"{PREFIX}/playlists/{missing}").status_code == 404
