import pytest

BODY = {"applies_to": "BOTH", "kind": "LICENCE_DOCUMENT", "description": "Licence page"}


@pytest.fixture
def track_id(client):
    created = client.post("/api/v1/tracks", json={"title": "T", "source_type": "AI_GENERATED"})
    assert created.status_code == 201
    return created.json()["id"]


def _post(client, track_id, reference):
    return client.post(f"/api/v1/tracks/{track_id}/evidence", json={**BODY, "reference": reference})


@pytest.mark.parametrize(
    "reference",
    [
        "https://example.com/licence",
        "http://example.com/terms",
        "Provider terms v3, section 2",
        "in the memory",
    ],
)
def test_links_and_plain_notes_are_accepted(client, track_id, reference):
    response = _post(client, track_id, reference)
    assert response.status_code == 201
    assert response.json()["evidence"][0]["reference"] == reference


@pytest.mark.parametrize(
    "reference",
    [
        "javascript:alert(1)",
        "JaVaScRiPt:alert(1)",
        "javascript:alert(1)",
        "java\tscript:alert(1)",
        "data:text/html,<script>x</script>",
        "vbscript:msgbox(1)",
        "file:///etc/passwd",
    ],
)
def test_script_and_file_urls_are_refused(client, track_id, reference):
    assert _post(client, track_id, reference).status_code == 422


@pytest.mark.parametrize("blank", ["", "   "])
def test_a_blank_reference_is_refused(client, track_id, blank):
    assert _post(client, track_id, blank).status_code == 422
