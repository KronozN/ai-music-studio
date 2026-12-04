# Phase 1 close-out

Date: 2026-12-03. Outcome: complete. A small hardening batch from Graphify's review is tracked below.

## Exit criteria

| Criterion | Evidence |
|---|---|
| A user cannot read, edit or approve another user's data | tests/test_tenancy.py: lists contain only the caller's rows, foreign IDs return 404 identical to missing ones, the database rejects cross-workspace links, RLS is enabled on every table, a role without bypass sees no rows. tests/test_roles.py: per-role permissions, submitter cannot approve with other members present |
| No X-Actor in application code | Removed in Step 1.6. test_the_actor_comes_from_the_token_not_from_a_header keeps the header in a test to prove it is ignored |
| Pipeline green in CI | web, api and contract jobs pass on the merged Step 1.8 pull request |

## Delivered

| Step | Result |
|---|---|
| 1.1 | Postgres, migration runner, baseline migration |
| 1.2 | API tests on Postgres, schema drift test, CI database |
| 1.3 | Supabase sign-in and sign-out, route protection |
| 1.4 | JWT verification, GET /me, workspaces |
| 1.5 | workspace_id on every table, composite foreign keys, RLS, two-user tests |
| 1.6 | Verified actors, role permissions, separation of duties |
| 1.7 | API types generated from OpenAPI |
| 1.8 | TanStack Query, React Hook Form with Zod, shadcn, Vitest; Dashboard and Playlists migrated |

Decisions: ADR-0001 to ADR-0018 in docs/adr.

## Differences from the plan

- Separation of duties arrived in 1.6 (planned for Phase 2).
- An optional X-Workspace-Id header was added so roles other than OWNER are testable.
- shadcn installed Base UI primitives.
- The type generator needs TypeScript 5.x (TypeScript 7 lacks the API it uses).
- Frontend tests were introduced in 1.8.

## Carried forward

- Five pages still use the old data pattern: music library, rights management and its detail page, playlist detail, user menu.
- No invitations, member management or workspace switcher.
- Self-approval appears in the audit trail and render manifest but not on a dashboard.
- Supabase database privileges for the anon and authenticated roles are not revoked yet; deny-by-default RLS covers it. Verify when the real Supabase database is first migrated.
- The production Supabase database is not connected. Local Postgres only.
- The readiness endpoint does not check key-set reachability.
- Audit rows written before migration 0004 have no actor ID.
- Graphify findings: see the hardening batch; the contract change H6 and generator experiment H7 are open.

## Counts (fill in)

    cd services/api && uv run pytest -q | tail -1
    pnpm test:web | tail -6
