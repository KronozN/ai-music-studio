# ADR-0019: Scoped music licences, approvals and revoke

Status: Accepted (2026-12-04)

## Context
The README requires composition and recording provenance to be stored separately, with
evidence appropriate to each source, and no ready playlist containing an unapproved track.
The current model has one `track_rights` row per track with two basis columns and a single set
of terms, so one licence record can silently vouch for both the work and the recording.

## Decision
- `music_licenses`: one row per (track, scope), scope COMPOSITION or RECORDING, carrying the
  README provenance fields. Both scopes are required for approval (`ams_core.licences`).
- `license_evidence`: `applies_to` is COMPOSITION, RECORDING or BOTH. Evidence must cover each scope.
- `approvals`: one row per reviewer decision, including revoke (to REJECTED, reason mandatory).
  `rights_events` remains the audit log. The render manifest references the approval row.
- Migration 0005 creates the tables; 0006 copies legacy rights into both scopes. Evidence becomes
  BOTH. Previously APPROVED tracks move to PENDING_REVIEW with a `REVIEW_REQUIRED_BY_MIGRATION`
  audit event, so no approval survives the model change. The all-zero UUID marks "no verified
  actor" (legacy rows and the migration itself). Old tables are dropped in a later migration.
- Territory and Content ID conditions are recorded, not gated (revisit if policy changes).

## Consequences
- Every existing track must be re-reviewed after migration (intended).
- The rights API and generated types change; the Rights and Music library pages move with them.

## Update 2026-12-10

The legacy `track_rights` and `rights_evidence` tables and their model classes were removed in migration `0007_drop_legacy_rights_tables.sql`. Data was copied to `music_licenses` and `license_evidence` by `0006`. Approved tracks were reset to `PENDING_REVIEW` by that backfill.
## Update 2026-12-10

The legacy `track_rights` and `rights_evidence` tables and their model classes were removed in migration `0007_drop_legacy_rights_tables.sql`. Their data was copied to `music_licenses` and `license_evidence` by `0006`, and approvals existing at that time were reset to `PENDING_REVIEW`.
