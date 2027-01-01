import json

import httpx
import pytest

from app.services.storage import StorageError, SupabaseStorage

SECRET_STYLE_KEY = "sb_secret_example"
JWT_STYLE_KEY = "eyJhbGciOiJIUzI1NiJ9.payload.signature"


def _storage(handler, key=SECRET_STYLE_KEY):
    client = httpx.Client(transport=httpx.MockTransport(handler))
    return SupabaseStorage("https://proj.supabase.co/", key, "license-evidence", client=client)


def test_put_posts_the_bytes_with_the_type_and_no_upsert():
    seen = []

    def handler(request):
        seen.append(request)
        return httpx.Response(200, json={"Key": "license-evidence/evidence/a b.pdf"})

    _storage(handler).put("evidence/a b.pdf", b"data", "application/pdf")

    request = seen[0]
    assert request.method == "POST"
    assert str(request.url) == (
        "https://proj.supabase.co/storage/v1/object/license-evidence/evidence/a%20b.pdf"
    )
    assert request.headers["content-type"] == "application/pdf"
    assert request.headers["x-upsert"] == "false"
    assert request.content == b"data"


def test_a_secret_style_key_is_sent_only_as_apikey():
    seen = []

    def handler(request):
        seen.append(request)
        return httpx.Response(200, json={})

    _storage(handler).delete("evidence/x.pdf")

    assert seen[0].headers["apikey"] == SECRET_STYLE_KEY
    assert "authorization" not in seen[0].headers


def test_a_jwt_style_key_is_also_sent_as_a_bearer_token():
    seen = []

    def handler(request):
        seen.append(request)
        return httpx.Response(200, json={})

    _storage(handler, key=JWT_STYLE_KEY).delete("evidence/x.pdf")

    assert seen[0].headers["apikey"] == JWT_STYLE_KEY
    assert seen[0].headers["authorization"] == f"Bearer {JWT_STYLE_KEY}"


def test_get_returns_the_stored_bytes():
    def handler(request):
        assert request.method == "GET"
        return httpx.Response(200, content=b"file-bytes")

    assert _storage(handler).get("evidence/x.pdf") == b"file-bytes"


def test_delete_uses_the_delete_method():
    seen = []

    def handler(request):
        seen.append(request.method)
        return httpx.Response(200, json={})

    _storage(handler).delete("evidence/x.pdf")
    assert seen == ["DELETE"]


def test_an_error_status_becomes_a_storage_error_without_leaking_the_key():
    def handler(request):
        return httpx.Response(500, json={"message": "boom"})

    with pytest.raises(StorageError) as caught:
        _storage(handler).get("evidence/x.pdf")

    assert "500" in str(caught.value)
    assert SECRET_STYLE_KEY not in str(caught.value)


def test_a_network_failure_becomes_a_storage_error():
    def handler(request):
        raise httpx.ConnectError("no route")

    with pytest.raises(StorageError):
        _storage(handler).put("evidence/x.pdf", b"d", "application/pdf")


@pytest.mark.parametrize(
    ("status", "message", "gone"),
    [
        (400, "Object not found", True),
        (404, "Object not found", True),
        (400, "Bucket not found", False),
        (403, "Object not found", False),
        (500, "boom", False),
    ],
)
def test_deleting_a_file_that_is_already_gone_succeeds(status, message, gone):
    storage = _storage(lambda request: httpx.Response(status, json={"message": message}))
    if gone:
        storage.delete("audio/a.mp3")
    else:
        with pytest.raises(StorageError):
            storage.delete("audio/a.mp3")


def test_a_signed_link_covers_one_file_for_a_limited_time():
    seen = []

    def handler(request):
        seen.append(request)
        signed = "/object/sign/license-evidence/audio/a%20b.mp3?token=abc"
        return httpx.Response(200, json={"signedURL": signed})

    url = _storage(handler).signed_url("audio/a b.mp3", 60)
    root = "https://proj.supabase.co/storage/v1/object/sign/license-evidence/audio/a%20b.mp3"
    assert url == f"{root}?token=abc"
    assert str(seen[0].url) == root
    assert seen[0].method == "POST"
    assert json.loads(seen[0].content) == {"expiresIn": 60}


@pytest.mark.parametrize("answer", [{}, [], {"signedURL": "https://evil.test/x"}])
def test_an_unexpected_answer_is_not_used_as_a_link(answer):
    with pytest.raises(StorageError):
        _storage(lambda request: httpx.Response(200, json=answer)).signed_url("a", 60)


def test_an_upload_link_covers_one_file_and_may_replace_it():
    seen = []

    def handler(request):
        seen.append(request)
        signed = "/object/upload/sign/license-evidence/renders/a.mp4?token=abc"
        return httpx.Response(200, json={"url": signed, "token": "abc"})

    root = "https://proj.supabase.co/storage/v1/object/upload/sign/license-evidence/renders/a.mp4"
    assert _storage(handler).signed_upload_url("renders/a.mp4") == f"{root}?token=abc"
    assert (seen[0].method, str(seen[0].url)) == ("POST", root)
    assert seen[0].headers["x-upsert"] == "true"
    with pytest.raises(StorageError):
        _storage(lambda r: httpx.Response(200, json={"url": "https://evil"})).signed_upload_url("a")
