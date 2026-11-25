# ADR-0016: Roles, verified actors and separation of duties

- Status: Accepted
- Date: 2026-11-25

## Context
The audit trail used an unverified X-Actor header, and every member of a workspace could do everything.

## Decision
- Audit rows store the verified user ID (actor_id, added_by_id, requested_by_id) plus the email as a readable label. The X-Actor header was removed.
- Rows written before migration 0004 keep a NULL ID. A NOT VALID check enforces the ID on all new rows.
- Permissions are defined per role in ams_core (READ, EDIT_CONTENT, REVIEW_RIGHTS, REQUEST_RENDER, PUBLISH). OWNER holds all of them. An unknown role gets none.
- Routes declare the permission they need. A missing permission returns 403. An object outside the caller's workspace returns 404.
- The caller may select a workspace with X-Workspace-Id. It is validated against membership, and a non-member gets 404.
- The latest submitter of a rights record cannot approve it when the workspace has other members. They may reject it. In a single-member workspace self-approval is allowed, recorded on the event as self_approved, and copied into the render manifest.

## Consequences
- Roles other than OWNER cannot be reached from the UI until invitations and a workspace switcher exist. Tests cover them by adding members directly.
- Later gates, such as publication, can require approvals that are not self-approved.

## Alternatives considered
- Forbidding self-approval outright: rejected because a solo user could then never approve anything.
- Backfilling actor IDs for old rows: rejected because the old values were unverified labels.

## Revisit when
Invitations are added, or approvals need to be blocked for anyone who edited the rights details, not just the submitter.
