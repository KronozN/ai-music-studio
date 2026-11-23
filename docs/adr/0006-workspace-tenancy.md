# ADR-0006: Workspace-based tenancy and roles

- Status: Accepted
- Date: 2026-11-23

## Context
The product is single-user today and may become a team tool.

## Decision
- Every table carries workspace_id from Phase 1. Each user gets a personal workspace on signup.
- Roles live in workspace_members: OWNER, PRODUCER, REVIEWER, PUBLISHER, VIEWER.
- The submitter of a rights record cannot be its approver when the workspace has more than one member. In a single-member workspace self-approval is allowed, logged, and shown on the dashboard.

## Consequences
- Every repository query filters by workspace_id.
- Adding teammates later needs no schema rewrite.

## Alternatives considered
- owner_id only: cheaper now, but needs a rewrite for teams.

## Revisit when
Cross-workspace sharing is requested.
