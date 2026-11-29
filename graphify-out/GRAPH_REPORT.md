# Graph Report - ai-music-studio  (2026-11-25)

## Corpus Check
- Corpus is ~20,854 words - fits in a single context window. You may not need a graph.

## Summary
- 727 nodes · 1544 edges · 39 communities (26 shown, 13 thin omitted)
- Extraction: 95% EXTRACTED · 5% INFERRED · 0% AMBIGUOUS · INFERRED: 71 edges (avg confidence: 0.88)
- Token cost: 24,000 input · 16,000 output

## Community Hubs (Navigation)
- FastAPI App Core
- Architecture Decision Records
- API Test Harness
- Domain Models & Rights
- Playlist Items API
- Health & DB Session
- Web Lint & Deps
- Root Tooling Config
- CI Postgres Service
- Web Dashboard Pages
- Dev Docker Compose
- Rights & Rendering Tests
- Tracks API Routes
- Auth Tests
- Web TS Config
- Playlists API Routes
- Next App Shell
- Supabase Client Auth
- Track Rights Page
- Library & Rights Pages
- Login Flow
- Settings & Queue Pages
- Playlist Tests
- Web Dependencies
- PNPM Workspace Config
- Root Layout Metadata
- Placeholder Icons
- Brand Logo Assets
- Workspace Packages
- PNPM Workspace Root
- ADR Template
- Playlist Tracks Table

## God Nodes (most connected - your core abstractions)
1. `Base` - 19 edges
2. `next` - 17 edges
3. `Track` - 17 edges
4. `compilerOptions` - 16 edges
5. `require_user()` - 16 edges
6. `Architecture decision record index` - 15 edges
7. `scripts` - 13 edges
8. `Production workflow` - 13 edges
9. `react` - 12 edges
10. `get_db()` - 12 edges

## Surprising Connections (you probably didn't know these)
- `Forward-only SQL migrations` --implements--> `Postgres SQL migrations as schema source of truth`  [INFERRED]
  infrastructure/migrations/README.md → docs/adr/0001-postgres-and-sql-migrations.md
- `test_models_match_migrated_schema()` --uses--> `Base`  [INFERRED]
  services/api/tests/test_database.py → services/api/app/db.py
- `Polling for job status` --conceptually_related_to--> `Next.js web application`  [INFERRED]
  docs/adr/0012-job-status-delivery.md → README.md
- `Postgres SQL migrations as schema source of truth` --conceptually_related_to--> `FastAPI backend`  [INFERRED]
  docs/adr/0001-postgres-and-sql-migrations.md → README.md
- `Shared ams_core package` --conceptually_related_to--> `FastAPI backend`  [INFERRED]
  docs/adr/0004-shared-python-core.md → README.md

## Import Cycles
- None detected.

## Hyperedges (group relationships)
- **Rights evidence and compliance controls** — readme_rights_compliance_controls, readme_music_licenses_table, readme_license_evidence_table, docs_adr_0003_table_naming_and_scoped_licences_scoped_licences, docs_adr_0011_evidence_storage_evidence_storage [INFERRED 0.85]
- **Asynchronous job execution pipeline** — readme_langgraph_workflow, readme_celery_redis_queue, readme_production_jobs_table, docs_adr_0005_langgraph_in_worker_langgraph_worker, docs_adr_0008_queue_semantics_queue_semantics, docs_adr_0012_job_status_delivery_job_polling [INFERRED 0.85]
- **Authentication and tenant isolation** — docs_adr_0006_workspace_tenancy_workspace_tenancy, docs_adr_0007_auth_and_database_access_api_mediated_access, docs_adr_0013_private_sign_in_private_sign_in, docs_adr_0014_jwt_verification_rules_jwt_rules, docs_adr_0015_tenant_isolation_tenant_isolation, readme_security_requirements [INFERRED 0.85]

## Communities (39 total, 13 thin omitted)

### Community 0 - "FastAPI App Core"
Cohesion: 0.05
Nodes (18): get_request_context(), RequestContext, require_user(), _unauthorized(), get_me(), Settings, AuthError, AuthUnavailable (+10 more)

### Community 1 - "Architecture Decision Records"
Cohesion: 0.06
Nodes (37): Next.js project, Architecture decision record index, agent_runs table, AI Music Studio, Versioned /api/v1 API, approvals table, Audio Engineer agent, Celery and Redis job queue (+29 more)

### Community 2 - "API Test Harness"
Cohesion: 0.06
Nodes (30): checksum(), main(), migrate(), migration_files(), to_psycopg_url(), client(), database_url(), engine() (+22 more)

### Community 3 - "Domain Models & Rights"
Cohesion: 0.07
Nodes (30): RightsEvent, Track, get(), list_all(), Conflict, add_track(), create_render_request(), list_items() (+22 more)

### Community 4 - "Playlist Items API"
Cohesion: 0.10
Nodes (26): add_playlist_track(), create_render_request(), _items(), list_playlist_tracks(), list_render_requests(), _playlist_or_404(), remove_playlist_track(), render_readiness() (+18 more)

### Community 5 - "Health & DB Session"
Cohesion: 0.11
Nodes (15): live(), ready(), Base, utc_now(), Playlist, PlaylistTrack, RenderRequest, RightsEvidence (+7 more)

### Community 6 - "Web Lint & Deps"
Cohesion: 0.08
Nodes (31): eslintConfig, react-dom@19.3.0, @supabase/supabase-js@^2.119.2, devDependencies, eslint@^9, eslint-config-next@16.4.6, tailwindcss@4.3.3, @tailwindcss/turbopack@4.3.3 (+23 more)

### Community 7 - "Root Tooling Config"
Cohesion: 0.07
Nodes (30): author, description, devDependencies, concurrently@^10.0.7, devEngines, packageManager, keywords, license (+22 more)

### Community 8 - "CI Postgres Service"
Cohesion: 0.07
Nodes (29): env, runs-on, services, steps, POSTGRES_DB, POSTGRES_PASSWORD, POSTGRES_USER, TEST_DATABASE_URL (+21 more)

### Community 9 - "Web Dashboard Pages"
Cohesion: 0.12
Nodes (18): PlaylistsPage(), api, ApiError, authHeaders(), Blocker, Evidence, Me, Playlist (+10 more)

### Community 10 - "Dev Docker Compose"
Cohesion: 0.09
Nodes (24): POSTGRES_DB, POSTGRES_PASSWORD, POSTGRES_USER, interval, retries, test, timeout, name (+16 more)

### Community 11 - "Rights & Rendering Tests"
Cohesion: 0.25
Nodes (24): add_evidence(), add_to_playlist(), approved_track(), complete_rights(), decide(), make_playlist(), make_track(), status_of() (+16 more)

### Community 12 - "Tracks API Routes"
Cohesion: 0.23
Nodes (10): get_actor(), add_evidence(), create_track(), decide(), _detail(), _get_or_404(), get_track(), list_tracks() (+2 more)

### Community 13 - "Auth Tests"
Cohesion: 0.18
Nodes (16): anonymous(), bearer(), get_playlists(), test_bad_claims_are_rejected(), test_different_users_get_different_workspaces(), test_health_endpoints_are_public(), test_me_creates_the_workspace_only_once(), test_me_returns_the_user_and_their_personal_workspace() (+8 more)

### Community 14 - "Web TS Config"
Cohesion: 0.11
Nodes (18): compilerOptions, allowJs, esModuleInterop, incremental, isolatedModules, jsx, lib, module (+10 more)

### Community 15 - "Playlists API Routes"
Cohesion: 0.19
Nodes (6): create_playlist(), get_playlist(), list_playlists(), create(), get(), list_all()

### Community 16 - "Next App Shell"
Cohesion: 0.23
Nodes (8): nextConfig, AppLayout(), instant, AppShell(), NAV_ITEMS, NavList(), SidebarNav(), next

### Community 17 - "Supabase Client Auth"
Cohesion: 0.25
Nodes (9): UserMenu(), createClient(), supabaseEnv(), PUBLIC_PATHS, redirectTo(), updateSession(), config, proxy() (+1 more)

### Community 18 - "Track Rights Page"
Cohesion: 0.19
Nodes (13): BASES, Form, fromTri(), KINDS, toForm(), TrackRightsPage(), run(), Tri (+5 more)

### Community 19 - "Library & Rights Pages"
Cohesion: 0.22
Nodes (8): MusicLibraryPage(), PlaylistDetailPage(), ORDER, RightsManagementPage(), StatusBadge(), styles, SourceType, TrackSummary

### Community 20 - "Login Flow"
Cohesion: 0.31
Nodes (9): LoginForm(), LoginContent(), LoginPage(), SearchParams, LoginState, signIn(), signOut(), safeNext() (+1 more)

### Community 21 - "Settings & Queue Pages"
Cohesion: 0.32
Nodes (6): Page(), Page(), Page(), Page(), Page(), PlaceholderPage()

### Community 22 - "Playlist Tests"
Cohesion: 0.32
Nodes (3): test_create_then_list_and_get(), test_invalid_payloads_rejected(), valid()

### Community 23 - "Web Dependencies"
Cohesion: 0.33
Nodes (6): dependencies, lucide-react@^1.77.0, next@16.4.6, react@19.3.0, @supabase/ssr@^0.12.7, lucide-react

### Community 24 - "PNPM Workspace Config"
Cohesion: 0.50
Nodes (3): allowBuilds, sharp, unrs-resolver

### Community 26 - "Placeholder Icons"
Cohesion: 0.67
Nodes (3): file.svg — generic document icon placeholder asset, globe.svg — generic globe icon placeholder asset, window.svg — browser window icon placeholder asset

## Knowledge Gaps
- **14 isolated node(s):** `api`, `ams-core`, `Audio Engineer agent`, `profiles table`, `playlists table` (+9 more)
  These have ≤1 connection - possible missing edges or undocumented components. (Counts symbols only; 233 node(s) total have ≤1 connection when file, concept and rationale nodes are included.)
- **13 thin communities (<3 nodes) omitted from report** — run `graphify query` to explore isolated nodes.

## Suggested Questions
_Questions this graph is uniquely positioned to answer:_

- **Why does `next` connect `Next App Shell` to `Web Lint & Deps`, `Web Dashboard Pages`, `Supabase Client Auth`, `Track Rights Page`, `Library & Rights Pages`, `Login Flow`, `Web Dependencies`, `Root Layout Metadata`?**
  _High betweenness centrality (0.015) - this node is a cross-community bridge._
- **Are the 2 inferred relationships involving `Base` (e.g. with `client()` and `test_models_match_migrated_schema()`) actually correct?**
  _`Base` has 2 INFERRED edges - model-reasoned connections that need verification._
- **What connects `api`, `ams-core`, `Audio Engineer agent` to the rest of the system?**
  _14 weakly-connected nodes found - possible documentation gaps or missing edges._
- **Should `FastAPI App Core` be split into smaller, more focused modules?**
  _Cohesion score 0.05407925407925408 - nodes in this community are weakly interconnected._
- **Why does `get_db()` connect `FastAPI App Core` to `API Test Harness`, `Playlist Items API`, `Health & DB Session`, `Tracks API Routes`, `Playlists API Routes`?**
  _High betweenness centrality (0.013) - this node is a cross-community bridge._
- **Should `Architecture Decision Records` be split into smaller, more focused modules?**
  _Cohesion score 0.06240084611316764 - nodes in this community are weakly interconnected._
- **Why does `Conflict` connect `Domain Models & Rights` to `FastAPI App Core`?**
  _High betweenness centrality (0.011) - this node is a cross-community bridge._