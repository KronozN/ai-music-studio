# ADR-0001: Postgres (Supabase) with SQL migrations as schema source of truth

- Status: Accepted
- Date: 2026-11-23

## Context
The README specifies Supabase Postgres with versioned SQL migrations. The first slices used SQLite and create_all for speed. create_all never alters existing tables, and row-level security needs Postgres.

## Decision
- Postgres is the target database in every environment from Phase 1.
- SQL files in infrastructure/migrations are the schema source of truth, applied by CI and deployments, never by hand.
- SQLAlchemy models map to that schema. CI applies migrations to an empty database and checks the models still match.
- Development data is disposable, so Phase 1 starts from a fresh baseline migration.

## Consequences
- SQL and ORM can drift; the CI check guards against it.
- Local development and tests need Postgres (infrastructure/docker).
- RLS policies and constraints become testable.

## Alternatives considered
- Alembic as the source of truth: rejected for now because RLS policies and Supabase tooling are SQL-native.
- Staying on SQLite: rejected because it cannot exercise RLS or Postgres-specific behaviour.

## Revisit when
The drift check costs more effort than it saves.
