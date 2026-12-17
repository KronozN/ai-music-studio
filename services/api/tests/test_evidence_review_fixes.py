import pytest

from app.main import app
from app.schemas.tracks import validate_reference
from app.services.rights import _discard
from app.services.storage import StorageError


class _ExplodingStorage:
    def __init__(self, error: Exception):
        self.error = error

    def delete(self, path: str) -> None:
        raise self.error


def test_discard_never_raises_on_an_unexpected_error():
    # Cleanup runs while another error is being reported; it must not replace it.
    _discard(_ExplodingStorage(RuntimeError("boom")), "evidence/x")


def test_discard_never_raises_on_a_storage_error():
    _discard(_ExplodingStorage(StorageError("down")), "evidence/x")


@pytest.mark.parametrize(
    "value",
    [
        "ftp://example.com/licence.pdf",
        "mailto:rights@example.com",
        "blob:https://example.com/1",
        "tel:+61400000000",
        "data:text/html,x",
        "file:///etc/passwd",
        " JavaScript:alert(1)",
        "java\nscript:alert(1)",
    ],
)
def test_links_must_be_http_or_https(value):
    with pytest.raises(ValueError):
        validate_reference(value)


@pytest.mark.parametrize(
    "value",
    [
        "https://example.com/licence",
        "http://example.com/a",
        "HTTPS://Example.com/a",
        "Contract ref: 123",
        "Licence no. 45-B",
        "Signed 2026-01-03 by Acme",
    ],
)
def test_https_links_and_plain_references_are_accepted(value):
    assert validate_reference(value) == value


def test_download_route_is_documented_as_a_file():
    path = "/api/v1/tracks/{track_id}/evidence/{evidence_id}/file"
    content = app.openapi()["paths"][path]["get"]["responses"]["200"]["content"]

    assert "application/json" not in content
    assert content["application/octet-stream"]["schema"] == {
        "type": "string",
        "format": "binary",
    }
