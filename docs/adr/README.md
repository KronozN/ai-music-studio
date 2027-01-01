# Architecture decision records

One file per decision. Change a decision by adding a new ADR that supersedes the old one, never by rewriting history.

| ADR | Decision | Status |
|---|---|---|
| [0001](0001-postgres-and-sql-migrations.md) | Postgres (Supabase) with SQL migrations as schema source of truth | Accepted |
| [0002](0002-status-vocabularies.md) | Separate job and rights status vocabularies | Accepted |
| [0003](0003-table-naming-and-scoped-licences.md) | README table names; licences recorded per scope | Accepted |
| [0004](0004-shared-python-core.md) | Shared ams_core package in a uv workspace | Accepted |
| [0005](0005-langgraph-in-worker.md) | LangGraph runs in the worker | Accepted |
| [0006](0006-workspace-tenancy.md) | Workspace-based tenancy and roles | Accepted |
| [0007](0007-auth-and-database-access.md) | API-mediated data access with RLS deny-by-default | Accepted |
| [0008](0008-queue-semantics.md) | Celery and Redis with Postgres as the source of truth | Accepted |
| [0009](0009-api-contract-generation.md) | TypeScript types generated from OpenAPI | Accepted |
| [0010](0010-frontend-patterns.md) | Frontend data and routing patterns | Accepted |
| [0011](0011-evidence-storage.md) | Private evidence bucket with signed uploads | Accepted |
| [0012](0012-job-status-delivery.md) | Polling for job status first | Accepted |
| [0013](0013-private-sign-in.md) | Private deployment: invite-only email and password sign-in | Accepted |
| [0014](0014-jwt-verification-rules.md) | JWT verification rules | Accepted |
| [0015](0015-tenant-isolation.md) | Tenant isolation in three layers | Accepted |
| [0016](0016-roles-and-verified-actors.md) | Roles, verified actors and separation of duties | Accepted |
| [0017](0017-generated-api-types.md) | Frontend API types are generated from the backend | Accepted |
| [0018](0018-frontend-data-layer.md) | Frontend data layer | Accepted |
| [0019](0019-scoped-music-licences.md) | Scoped music licences, approvals and revoke | Accepted |
| [0020](0020-production-jobs-and-agent-limits.md) | Production jobs, stages and limits on agents | Accepted |
| [0021](0021-shared-database-models.md) | Shared ams_db package for the database models | Accepted |
| [0022](0022-worker-dispatch-and-leases.md) | Worker dispatch from Postgres, with stage leases | Accepted |
| [0023](0023-playlist-planner.md) | Playlist planner with replaceable providers | Accepted |
| [0024](0024-qwen-through-hugging-face.md) | Qwen3.8 27B through Hugging Face | Accepted |
| [0025](0025-track-audio-files.md) | Audio files for tracks | Accepted |
| [0026](0026-removing-tracks-and-file-tags.md) | Removing tracks, and file tags as suggestions | Accepted |
| [0027](0027-audio-checks.md) | Checking audio files with FFmpeg | Accepted |
| [0028](0028-preview-videos.md) | Preview videos | Accepted |
| [0029](0029-playlist-background-pictures.md) | Background pictures for playlists | Accepted |
