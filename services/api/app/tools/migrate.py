"""Forward-only SQL migration runner.

Usage: uv run python -m app.tools.migrate [--database-url URL]

Applies infrastructure/migrations/NNNN_name.sql files in order. Each file runs in one
transaction and is recorded with its checksum. Editing an applied file is an error:
add a new migration instead.
"""

import argparse
import hashlib
import sys
from pathlib import Path

import psycopg

from app.core.config import settings

# services/api/app/tools/migrate.py -> repository root is four levels up from this folder
MIGRATIONS_DIR = Path(__file__).resolve().parents[4] / "infrastructure" / "migrations"
LOCK_KEY = 727_001  # arbitrary constant shared by every runner


def to_psycopg_url(url: str) -> str:
    """Convert a SQLAlchemy URL (postgresql+psycopg://) to a plain libpq URL."""
    return url.replace("postgresql+psycopg://", "postgresql://", 1)


def migration_files(directory: Path = MIGRATIONS_DIR) -> list[Path]:
    return sorted(directory.glob("[0-9][0-9][0-9][0-9]_*.sql"))


def checksum(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def migrate(database_url: str, directory: Path = MIGRATIONS_DIR) -> list[str]:
    """Apply pending migrations in order. Returns the versions applied by this call."""
    applied_now: list[str] = []
    with psycopg.connect(to_psycopg_url(database_url), autocommit=True) as conn:
        conn.execute("select pg_advisory_lock(%s)", (LOCK_KEY,))
        try:
            conn.execute(
                """
                create table if not exists schema_migrations (
                    version text primary key,
                    checksum text not null,
                    applied_at timestamptz not null default now()
                )
                """
            )
            done = dict(
                conn.execute("select version, checksum from schema_migrations").fetchall()
            )
            for path in migration_files(directory):
                version = path.stem
                digest = checksum(path)
                if version in done:
                    if done[version] != digest:
                        raise RuntimeError(
                            f"Migration {version} was modified after it was applied. "
                            "Add a new migration instead of editing it."
                        )
                    continue
                with conn.transaction():
                    conn.execute(path.read_text(encoding="utf-8"))
                    conn.execute(
                        "insert into schema_migrations (version, checksum) values (%s, %s)",
                        (version, digest),
                    )
                applied_now.append(version)
        finally:
            conn.execute("select pg_advisory_unlock(%s)", (LOCK_KEY,))
    return applied_now


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--database-url", default=settings.database_url)
    args = parser.parse_args()

    if not args.database_url.startswith("postgresql"):
        print("DATABASE_URL must be a PostgreSQL URL.", file=sys.stderr)
        return 2

    applied = migrate(args.database_url)
    print(f"Applied: {', '.join(applied)}" if applied else "Nothing to apply.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())