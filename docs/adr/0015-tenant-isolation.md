# ADR-0015: Tenant isolation in three layers

- Status: Accepted
- Date: 2026-11-24

## Context
A user must never read or change another workspace's data (ADR-0006, ADR-0007). A single check is one bug away from a leak.

## Decision
- Every application table carries workspace_id.
- Application layer: every repository and service function requires workspace_id. Routes obtain it from the verified request context, never from the request body.
- Foreign objects are reported as 404, identical to missing ones, so existence is not revealed.
- Database layer: child tables reference parents with composite foreign keys that include workspace_id, so a row cannot point across workspaces. Audit tables remain append-only.
- Row-level security is enabled on every table, with no policies. Privileged connections (the API, migrations) bypass it. Anything else sees nothing.
- A test fails if any route is unauthenticated or any public table lacks RLS.

## Consequences
- New tables must add workspace_id, a composite foreign key where they have a parent, and RLS. The tests above fail otherwise.
- The API connection must remain a privileged role. Granting it row visibility through policies is a separate decision.

## Alternatives considered
- Automatic session-level filtering: rejected as hidden behaviour that fails silently when bypassed.
- owner_id only: rejected in ADR-0006.

## Revisit when
Users can belong to several workspaces, or share objects between them.
