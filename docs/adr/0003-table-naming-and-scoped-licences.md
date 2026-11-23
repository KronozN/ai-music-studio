# ADR-0003: README table names; licences recorded per scope

- Status: Accepted
- Date: 2026-11-23

## Context
The README requires separate composition and recording provenance. The first rights model held both as two columns on one row (track_rights).

## Decision
- Adopt README names: music_licenses, license_evidence, approvals.
- music_licenses has one row per (track, scope), where scope is COMPOSITION or RECORDING, each with its own holder, validity and provenance fields.
- license_evidence has an applies_to field (COMPOSITION, RECORDING or BOTH).
- render_requests is replaced by video_outputs when jobs arrive (Phase 3). rights_events is kept, then folded into audit_events.

## Consequences
- Approval requires both scopes to be complete.
- Phase 2 migrates the rights tables and forms.

## Alternatives considered
- Keep one row with two basis columns: rejected because it cannot hold separate holders, evidence and validity per scope.

## Revisit when
A third scope (for example sync rights) is needed.
