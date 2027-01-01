import pytest
from ams_db.base import Base
from sqlalchemy import inspect, text
from sqlalchemy.exc import DBAPIError

from app.tools.migrate import migrate

API = "/api/v1"


def test_models_match_migrated_schema(engine):
    inspector = inspect(engine)
    db_tables = set(inspector.get_table_names()) - {"schema_migrations"}
    assert db_tables == set(Base.metadata.tables)

    for name, table in Base.metadata.tables.items():
        db_columns = {c["name"]: c["nullable"] for c in inspector.get_columns(name)}
        model_columns = {c.name: c.nullable for c in table.columns}
        assert db_columns == model_columns, f"column mismatch in {name}"


def test_migrations_are_idempotent(engine, database_url):
    assert migrate(database_url) == []


def test_rights_events_are_append_only(client, engine):
    created = client.post(f"{API}/tracks", json={"title": "t", "source_type": "AI_GENERATED"})
    assert created.status_code == 201

    with pytest.raises(DBAPIError), engine.begin() as conn:
        conn.execute(text("update rights_events set actor = 'tampered'"))


def test_append_only_tables_cannot_be_emptied_either(client, engine):
    found = text(
        "select tgrelid::regclass::text from pg_trigger "
        "where tgfoid = 'forbid_modification'::regproc and tgname like '%append_only'"
    )
    with engine.connect() as conn:
        tables = list(conn.scalars(found))
    assert {"rights_events", "approvals", "playlist_background_events"} <= set(tables)
    for table in tables:
        with pytest.raises(DBAPIError, match="append-only"), engine.begin() as conn:
            conn.execute(text(f"truncate {table} cascade"))
