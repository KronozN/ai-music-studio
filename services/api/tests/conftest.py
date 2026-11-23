import os

import psycopg
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url
from sqlalchemy.orm import sessionmaker

from app import models  # noqa: F401  (registers tables on Base.metadata)
from app.db import Base, get_db
from app.main import app
from app.tools.migrate import migrate, to_psycopg_url

TEST_DATABASE_URL = os.environ.get(
    "TEST_DATABASE_URL",
    "postgresql+psycopg://ams:ams_dev_password@localhost:5433/ams_test",
)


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


@pytest.fixture
def client(engine):
    tables = ", ".join(t.name for t in Base.metadata.sorted_tables)
    with engine.begin() as conn:
        conn.execute(text(f"truncate {tables} restart identity cascade"))

    Session = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)

    def override_db():
        with Session() as session:
            yield session

    app.dependency_overrides[get_db] = override_db
    yield TestClient(app)
    app.dependency_overrides.clear()