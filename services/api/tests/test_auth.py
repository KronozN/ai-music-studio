import time
import uuid

import pytest
from cryptography.hazmat.primitives.asymmetric import ec
from fastapi.testclient import TestClient
from jwt.exceptions import PyJWKClientConnectionError
from sqlalchemy import text

from app.core.security import TokenVerifier, get_token_verifier
from app.main import app

API = "/api/v1"


def anonymous() -> TestClient:
    return TestClient(app)


def bearer(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def get_playlists(token: str):
    return anonymous().get(f"{API}/playlists", headers=bearer(token))


def test_health_endpoints_are_public(client):
    assert anonymous().get(f"{API}/health/live").status_code == 200
    assert anonymous().get(f"{API}/health/ready").status_code == 200


def test_missing_token_is_rejected(client):
    response = anonymous().get(f"{API}/playlists")
    assert response.status_code == 401
    assert response.headers["www-authenticate"] == "Bearer"


def test_non_bearer_scheme_and_garbage_are_rejected(client):
    basic = {"Authorization": "Basic dXNlcjpwYXNz"}
    assert anonymous().get(f"{API}/playlists", headers=basic).status_code == 401
    assert get_playlists("not-a-jwt").status_code == 401


def test_valid_token_is_accepted(client, make_token):
    assert get_playlists(make_token()).status_code == 200


@pytest.mark.parametrize(
    "overrides",
    [
        {"exp": int(time.time()) - 3600},
        {"aud": "anon"},
        {"iss": "https://evil.example/auth/v1"},
        {"role": "anon"},
        {"is_anonymous": True},
        {"sub": "not-a-uuid"},
    ],
    ids=[
        "expired",
        "wrong-audience",
        "wrong-issuer",
        "wrong-role",
        "anonymous-user",
        "bad-subject",
    ],
)
def test_bad_claims_are_rejected(client, make_token, overrides):
    assert get_playlists(make_token(**overrides)).status_code == 401


@pytest.mark.parametrize("missing", ["exp", "iat", "sub", "iss", "aud"])
def test_required_claims_must_be_present(client, make_token, missing):
    assert get_playlists(make_token(drop=(missing,))).status_code == 401


def test_token_signed_with_another_key_is_rejected(client, make_token):
    other_key = ec.generate_private_key(ec.SECP256R1())
    assert get_playlists(make_token(key=other_key)).status_code == 401


def test_shared_secret_algorithm_is_rejected(client, make_token):
    token = make_token(key="x" * 32, algorithm="HS256")
    assert get_playlists(token).status_code == 401


def test_unsigned_token_is_rejected(client, make_token):
    token = make_token(key=None, algorithm="none")
    assert get_playlists(token).status_code == 401


def test_unreachable_signing_keys_return_503(client, make_token):
    def unreachable(_token):
        raise PyJWKClientConnectionError("keys endpoint is down")

    verifier = TokenVerifier(unreachable, issuer="unused", audience="unused")
    app.dependency_overrides[get_token_verifier] = lambda: verifier
    assert get_playlists(make_token()).status_code == 503


def test_me_returns_the_user_and_their_personal_workspace(client, make_token):
    user_id = str(uuid.uuid4())
    token = make_token(sub=user_id, email="a@example.com")
    body = anonymous().get(f"{API}/me", headers=bearer(token)).json()
    assert body["user"] == {"id": user_id, "email": "a@example.com"}
    assert body["workspace"]["name"] == "Personal workspace"
    assert body["workspace"]["role"] == "OWNER"


def test_me_creates_the_workspace_only_once(client, engine, make_token):
    headers = bearer(make_token())
    first = anonymous().get(f"{API}/me", headers=headers).json()["workspace"]["id"]
    second = anonymous().get(f"{API}/me", headers=headers).json()["workspace"]["id"]
    assert first == second
    with engine.connect() as conn:
        assert conn.execute(text("select count(*) from workspaces")).scalar_one() == 1
        assert conn.execute(text("select count(*) from workspace_members")).scalar_one() == 1


def test_different_users_get_different_workspaces(client, make_token):
    first = anonymous().get(f"{API}/me", headers=bearer(make_token())).json()
    second = anonymous().get(f"{API}/me", headers=bearer(make_token())).json()
    assert first["workspace"]["id"] != second["workspace"]["id"]
