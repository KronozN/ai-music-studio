import ams_db.models  # noqa: F401
from ams_db.base import Base
from sqlalchemy import text

LEGACY = {"track_rights", "rights_evidence"}


def test_legacy_rights_tables_are_gone_from_the_database(engine):
    with engine.connect() as conn:
        present = {
            row[0]
            for row in conn.execute(
                text(
                    "select tablename from pg_tables where schemaname = 'public' "
                    "and tablename in ('track_rights', 'rights_evidence')"
                )
            )
        }
    assert present == set()


def test_models_no_longer_map_the_legacy_tables():
    assert not LEGACY & set(Base.metadata.tables)
