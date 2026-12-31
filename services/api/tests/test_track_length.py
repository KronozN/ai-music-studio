import pytest

API = "/api/v1"


@pytest.fixture
def track(client):
    return client.post(
        f"{API}/tracks", json={"title": "Dawn", "source_type": "AI_GENERATED"}
    ).json()


def test_a_length_can_be_added_and_corrected_without_touching_rights(client, track):
    url = f"{API}/tracks/{track['id']}"
    before = client.get(url).json()
    for seconds in (200, 205):
        after = client.patch(url, json={"duration_seconds": seconds})
        assert after.status_code == 200, after.text
        assert after.json() == {**before, "duration_seconds": seconds}


@pytest.mark.parametrize("value", [0, -1, 86_401, None, "abc"])
def test_impossible_lengths_are_refused(client, track, value):
    response = client.patch(f"{API}/tracks/{track['id']}", json={"duration_seconds": value})
    assert response.status_code == 422


def test_only_editors_of_the_same_workspace_can_change_it(client, make_client, add_member, track):
    url, body = f"{API}/tracks/{track['id']}", {"duration_seconds": 200}
    assert make_client().patch(url, json=body).status_code == 404
    assert add_member("VIEWER").patch(url, json=body).status_code == 403
    assert client.get(url).json()["duration_seconds"] is None
