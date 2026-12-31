# ADR-0021: Shared ams_db package for the database models

- Status: Accepted
- Date: 2026-12-31

## Context
The worker must read and write jobs, playlists and tracks. The models lived in the API package, which the worker may not import, and `ams_core` must stay free of ORM code (both ADR-0004).

## Decision
- `services/db` holds the package `ams_db`: the SQLAlchemy base and every model. It joins the uv workspace.
- The API and the worker both depend on `ams_db`, which depends on `ams_core`. `ams_db` never imports the API or a web framework, and a test enforces that.
- Each service creates its own engine and sessions from its own settings.
- SQL migrations remain the schema source of truth (ADR-0001). The runner and the drift test stay in the API.

## Consequences
- The API and the worker cannot disagree about the tables.
- A model change affects both services, so they are tested and deployed together.
- ADR-0004 still holds: its rules on `ams_core` and on not importing the API are unchanged.

## Alternatives considered
- Separate database code in the worker: rejected because it would drift from the API's.
- Models in `ams_core`: rejected because the rules must stay usable without a database.

## Revisit when
The services need separate databases or separate release schedules.
