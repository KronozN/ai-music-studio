import os
import time
import uuid

import jwt
import psycopg
import pytest
from ams_db import models  # noqa: F401  (registers tables on Base.metadata)
from ams_db.base import Base
from cryptography.hazmat.primitives.asymmetric import ec
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url
from sqlalchemy.orm import sessionmaker

from app.api.deps import (
    get_evidence_storage,
    get_media_storage,
    get_media_storage_if_configured,
)
from app.core.security import TokenVerifier, get_token_verifier
from app.db import get_db
from app.main import app
from app.services.storage import StorageError
from app.tools.migrate import migrate, to_psycopg_url

TEST_DATABASE_URL = os.environ.get(
    "TEST_DATABASE_URL",
    "postgresql+psycopg://ams:ams_dev_password@localhost:5433/ams_test",
)

ISSUER = "https://test-project.supabase.co/auth/v1"
AUDIENCE = "authenticated"
KEY_ID = "test-key-1"
DEFAULT_USER_ID = "11111111-1111-4111-8111-111111111111"
_DEFAULT_KEY = object()


def _recreate_database(url: str) -> None:
    """Drop and recreate the test database via the maintenance database."""
    target = make_url(url)
    admin = target.set(database="postgres")
    admin_url = to_psycopg_url(admin.render_as_string(hide_password=False))
    with psycopg.connect(admin_url, autocommit=True) as conn:
        conn.execute(f'drop database if exists "{target.database}" with (force)')
        conn.execute(f'create database "{target.database}"')


@pytest.fixture(scope="session")
def database_url() -> str:
    return TEST_DATABASE_URL


@pytest.fixture(scope="session")
def engine(database_url):
    try:
        _recreate_database(database_url)
    except psycopg.OperationalError as exc:
        pytest.exit(
            f"Cannot reach Postgres for the tests ({exc}). Run `pnpm infra:up` first.",
            returncode=2,
        )
    migrate(database_url)
    eng = create_engine(database_url, pool_pre_ping=True)
    yield eng
    eng.dispose()


@pytest.fixture(scope="session")
def signing_key():
    return ec.generate_private_key(ec.SECP256R1())


@pytest.fixture(scope="session")
def make_token(signing_key):
    def _make(*, key=_DEFAULT_KEY, algorithm="ES256", drop=(), **claim_overrides) -> str:
        now = int(time.time())
        claims = {
            "iss": ISSUER,
            "aud": AUDIENCE,
            "sub": str(uuid.uuid4()),
            "email": "user@example.com",
            "role": "authenticated",
            "is_anonymous": False,
            "iat": now,
            "exp": now + 3600,
        }
        claims.update(claim_overrides)
        for name in drop:
            claims.pop(name, None)
        signing = signing_key if key is _DEFAULT_KEY else key
        return jwt.encode(claims, signing, algorithm=algorithm, headers={"kid": KEY_ID})

    return _make


@pytest.fixture(scope="session")
def verifier(signing_key):
    return TokenVerifier(
        key_resolver=lambda _token: signing_key.public_key(),
        issuer=ISSUER,
        audience=AUDIENCE,
    )


@pytest.fixture(autouse=True)
def _test_verifier(verifier):
    """No test may use the real verifier or read Supabase settings from .env."""
    app.dependency_overrides[get_token_verifier] = lambda: verifier
    yield
    app.dependency_overrides.clear()


@pytest.fixture
def client(engine, signing_key, make_token):
    """A client signed in as the default test user, with a clean database."""
    tables = ", ".join(t.name for t in Base.metadata.sorted_tables)
    with engine.begin() as conn:
        # Only tests may empty the append-only tables: this skips their triggers.
        conn.execute(text("set local session_replication_role = replica"))
        conn.execute(text(f"truncate {tables} restart identity cascade"))

    Session = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)

    def override_db():
        with Session() as session:
            yield session

    app.dependency_overrides[get_db] = override_db

    token = make_token(sub=DEFAULT_USER_ID)

    yield TestClient(app, headers={"Authorization": f"Bearer {token}"})


@pytest.fixture
def make_client(client, make_token):
    """Clients signed in as other users. Depends on `client` for the database and overrides."""

    def _make(user_id: str | None = None) -> TestClient:
        token = make_token(sub=user_id or str(uuid.uuid4()))
        return TestClient(app, headers={"Authorization": f"Bearer {token}"})

    return _make


@pytest.fixture
def add_member(client, engine, make_token):
    """Add a user to the default user's workspace with a role. Returns a client for them."""

    def _add(role: str) -> TestClient:
        workspace_id = client.get("/api/v1/me").json()["workspace"]["id"]
        user_id = str(uuid.uuid4())
        with engine.begin() as conn:
            conn.execute(
                text(
                    "insert into workspace_members (workspace_id, user_id, role) "
                    "values (:workspace, :user, :role)"
                ),
                {"workspace": workspace_id, "user": user_id, "role": role},
            )
        token = make_token(sub=user_id, email=f"{role.lower()}@example.com")
        return TestClient(
            app,
            headers={"Authorization": f"Bearer {token}", "X-Workspace-Id": workspace_id},
        )

    return _add


class MemoryStorage:
    """In-memory stand-in for the file store. Tests never touch Supabase."""

    def __init__(self):
        self.objects: dict[str, tuple[bytes, str]] = {}
        self.deleted: list[str] = []
        self.fail_put = False
        self.fail_get = False
        self.fail_sign = False
        self.signed = 0

    def put(self, path, data, content_type):
        if self.fail_put:
            raise StorageError("put failed")
        self.objects[path] = (data, content_type)

    def get(self, path):
        if self.fail_get or path not in self.objects:
            raise StorageError("get failed")
        return self.objects[path][0]

    def delete(self, path):
        self.deleted.append(path)
        self.objects.pop(path, None)

    def signed_url(self, path, seconds):
        if self.fail_sign:
            raise StorageError("sign failed")
        self.signed += 1
        return f"https://storage.test/{path}?token={self.signed}"

    def signed_upload_url(self, path):
        if self.fail_sign:
            raise StorageError("sign failed")
        return f"https://storage.test/upload/{path}?token=write"


@pytest.fixture
def storage():
    return MemoryStorage()


@pytest.fixture
def media():
    return MemoryStorage()


@pytest.fixture(autouse=True)
def _test_storage(storage, media):
    """Route every request to the in-memory store; never touch real Supabase."""
    app.dependency_overrides[get_evidence_storage] = lambda: storage
    app.dependency_overrides[get_media_storage] = lambda: media
    app.dependency_overrides[get_media_storage_if_configured] = lambda: media
    yield
    app.dependency_overrides.pop(get_evidence_storage, None)
    app.dependency_overrides.pop(get_media_storage, None)
    app.dependency_overrides.pop(get_media_storage_if_configured, None)
