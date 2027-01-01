# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## What this is

AI Music Studio: a platform for building music playlists, tracking track-level rights/provenance, rendering long-form videos and preparing YouTube uploads, with human approval gates. The README describes the full target design (LangGraph agents, Celery workers, FFmpeg rendering, YouTube upload); much of it is **not built yet**. What exists today: the Next.js web app, the FastAPI API (playlists, tracks, rights review, render readiness, workspaces/roles, jobs), the Celery worker (job pipeline only, no agents yet), and the shared `ams_core` and `ams_db` Python packages. The README's repository tree is aspirational.

Architecture decisions are recorded in `docs/adr/` (index in `docs/adr/README.md`). Read the relevant ADR before changing auth, tenancy, status vocabularies, migrations or the frontend data layer. Change a decision by adding a superseding ADR, never by rewriting an old one.

## Commands

Run from the repository root unless noted. Postgres runs on **localhost:5433** (not 5432) and Redis on 6379.

```bash
pnpm infra:up            # start Postgres + Redis (docker compose, infrastructure/docker/)
pnpm infra:down          # stop, keep data;  pnpm infra:reset deletes local data
pnpm dev:all             # infra + web (3000) + API (8000) + worker
pnpm dev                 # web only;  pnpm dev:api  API only;  pnpm dev:worker  worker only
pnpm db:migrate          # apply infrastructure/migrations/*.sql

pnpm lint                # all JS workspaces
pnpm typecheck
pnpm build
pnpm test                # all JS workspace tests (currently Vitest in apps/web; also pnpm test:web)
pnpm --filter web exec vitest run src/lib/api.test.ts        # one test file
pnpm --filter web exec vitest run -t "test name"             # by name

pnpm types:generate      # regenerate packages/shared-types from the API's OpenAPI schema
```

Python (uv workspace, members `services/api`, `services/core`, `services/db` and `services/worker`):

```bash
cd services/api
uv sync
uv run ruff check --config ./pyproject.toml --force-exclude
uv run pytest -q                                   # API tests (needs Postgres: pnpm infra:up)
uv run pytest tests/test_rights_and_rendering.py::test_name -q
uv run pytest ../core/tests -q                     # ams_core tests
uv run --directory ../worker pytest -q             # worker tests (own database, ams_worker_test)
```

API tests drop and recreate a database named `ams_test` (`TEST_DATABASE_URL`, default on port 5433), apply all migrations, and truncate tables between tests. JWTs are signed with a test key generated for each session; tests never touch real Supabase.

Env files: copy `.env.example` into `apps/web/.env.local` and `services/api/.env`.

## Architecture

### Monorepo layout
- `apps/web`: Next.js App Router (Next 16, React 19, Tailwind 4, shadcn/ui). Read `apps/web/AGENTS.md`: this Next.js version differs from your training data, so check `apps/web/node_modules/next/dist/docs/` before writing Next code.
- `services/api`: FastAPI with SQLAlchemy 2 and psycopg. Routes live in `app/api/v1/` → services (`app/services/`) → repositories → models (in `ams_db`). Routes stay thin; business rules go in services.
- `services/core` (`ams_core`): pure-Python domain rules shared by the API and the future worker: enums (status vocabularies, roles, source types), `permissions.py` (role → permission map, fails closed for unknown roles), and `rights_rules.unmet_requirements()` (the deterministic rights checklist). Keep it free of ORM and web imports.
- `services/db` (`ams_db`): the SQLAlchemy base and all models, shared by the API and the future worker (ADR-0021). It must never import the API or a web framework.
- `services/worker` (`ams_worker`): Celery app and `runner.py`, which runs jobs step by step (ADR-0022). Postgres holds all job state; the API never talks to the queue. Pipelines are defined in `ams_core.jobs.PIPELINES` and step code in `handlers.py`. Handlers must be safe to repeat. The playlist planner (ADR-0023) gets its plans from a provider: `fake` (the default, free) or `huggingface` (Qwen3.8 27B, paid, ADR-0024). Tests must never call the real one. Every paid call goes between `budget.reserve` and `settle`, and every reply is kept in `agent_runs`. Audio checks (ADR-0027) need `ffmpeg` on the PATH; the worker has no storage key and reads each file through a signed link in `production_jobs.source_url`, which must never be logged or returned. Preview videos (ADR-0028) work the same way, with links in `render_requests.links`; anything that stores a track's music must also be erased by `services/removal.py`. A playlist's background picture (ADR-0029) has its own rights record and review in `services/backgrounds.py`; only an approved one may be used in a video. The worker does not auto-reload: restart it after a change.
- `packages/shared-types`: **generated** TypeScript types (`openapi.json` → `src/schema.d.ts`). Never edit by hand.
- `infrastructure/migrations`: SQL is the schema source of truth (ADR-0001).

### API contract flow
Pydantic schemas in `services/api/app/schemas/` → `pnpm types:generate` → `packages/shared-types` → `apps/web/src/lib/api.ts` re-exports them under friendly names (`Playlist`, `TrackDetail`, …). After changing any API schema, run `pnpm types:generate` and commit `packages/shared-types`; the CI `contract` job fails if they are out of date.

### Auth, tenancy and permissions (ADR-0006/0007/0014/0015/0016)
- The browser authenticates with Supabase; the API verifies the Supabase JWT itself (`app/core/security.py`). The web app never talks to the database directly: all data goes through the API, and RLS is enabled with **no policies** (deny-by-default) on every table.
- `app/api/deps.py` builds a `RequestContext` (user, workspace_id, role). The workspace comes from the `X-Workspace-Id` header, or else the user's auto-created personal workspace. A non-member gets 404, not 403.
- Routes declare permission through the `CanRead` / `CanEdit` / `CanReview` / `CanRequestRender` dependency aliases.
- Tenant isolation rules: every table has `workspace_id`; every repository/service function takes `workspace_id` from the request context (never from the request body); child tables use composite foreign keys that include `workspace_id`; objects from another workspace return 404. A new table therefore needs `workspace_id`, a composite FK to its parent, and `enable row level security`. Tests fail if a public table lacks RLS or a route is unauthenticated.

### Rights workflow
Track rights status: `PENDING → PENDING_REVIEW → APPROVED | REJECTED` (`app/services/rights.py`). Every transition appends a `RightsEvent` (append-only audit). Rules enforced in code, not left to an LLM:
- Submitting and approving both require `unmet_requirements()` to be empty; if not, `Conflict` returns 409 with a `blockers` list.
- Editing rights on an APPROVED track sends it back to PENDING_REVIEW; editing a REJECTED track reopens it as PENDING. Identical saves are no-ops.
- Four-eyes: the submitter cannot approve their own submission when the workspace has more than one member. In a solo workspace it is allowed but recorded as `self_approved`.
- New audio on a track counts as an edit, because rights are approved for one recording (ADR-0025). Audio files are append-only `media_assets` rows; the newest is current.
- Tracks are never deleted from the database. `services/removal.py` takes one out of the library and erases its audio (ADR-0026), so any new query for usable tracks must filter `Track.removed_at.is_(None)`. Tags read from a file are suggestions and must never set rights fields by themselves.
- Job and rights status vocabularies are deliberately separate (ADR-0002).

Service-layer errors (`app/services/errors.py`): raise `Conflict` (409, with blockers) or `PermissionDenied` (403); `main.py` maps them to responses.

### Migrations
`NNNN_description.sql`, forward-only, applied in sorted order by `app/tools/migrate.py`, one transaction per file. The runner stores a checksum and **refuses to run if an applied migration was edited**, so always add a new file instead. Two files already share the prefix `0002`; don't renumber them (existing databases record them by name), and give each new migration the next unused number.

### Frontend data layer (ADR-0010, ADR-0018)
- Pages are server components that await `params` and pass plain props to client components. Hooks that read the URL go in small client components wrapped in Suspense, because Cache Components makes prerendering fail otherwise. Dynamic routes need a `loading.tsx`.
- Server state uses TanStack Query through typed hooks in `src/lib/query/hooks.ts` (keys in `keys.ts`). Pages never fetch inside `useEffect`.
- `src/lib/api.ts` `request()`: 15-second timeout; an unreachable API or a timeout is `ApiError` with status 0; it reads `Retry-After`. Queries retry only transient failures (0, 429, 5xx gateway codes) up to twice; mutations never retry automatically.
- Forms use React Hook Form with a Zod schema that mirrors the API's validation, kept next to the form in `src/features/<feature>/`. Forms lock against double submission.
- The app is dark-only.
- Job screens (`src/features/jobs/`) poll with `useJobs`: often while a job runs, slowly while it waits for a person, and not at all once every job is finished (ADR-0012).
- Vitest with Testing Library covers client components and hooks. Async Server Components are not unit tested.
