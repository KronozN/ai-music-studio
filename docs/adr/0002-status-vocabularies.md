# ADR-0002: Separate job and rights status vocabularies

- Status: Accepted
- Date: 2026-11-23

## Context
The README defines job statuses (PENDING, PROCESSING, PENDING_REVIEW, COMPLETED, FAILED, CANCELLED, APPROVED, REJECTED). The rights register used NEEDS_REVIEW for tracks awaiting a reviewer.

## Decision
- Job statuses follow the README set.
- Track rights status is stored as PENDING, PENDING_REVIEW, APPROVED, REJECTED. NEEDS_REVIEW was renamed to PENDING_REVIEW (Phase 0, Step 4).
- EXPIRED is derived from the licence end date and is never stored.

## Consequences
- Two vocabularies exist on purpose: one for the lifecycle of a job, one for the legal state of a track.
- UI and docs must always say which one a status belongs to.

## Alternatives considered
- One global vocabulary: rejected because job and rights lifecycles differ.

## Revisit when
A third entity needs review states and the overlap becomes confusing.
