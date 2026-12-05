-- 0006_backfill_scoped_licences.sql
-- Copy legacy rights data into the scoped tables and require re-review of old approvals.
-- The all-zero UUID marks "no verified actor" (legacy rows and this migration).

insert into music_licenses (
    track_id, scope, workspace_id, basis, commercial_use_allowed, youtube_use_allowed,
    attribution_required, attribution_text, terms_ref, valid_until, updated_at
)
select
    r.track_id,
    s.scope,
    r.workspace_id,
    case s.scope when 'COMPOSITION' then r.composition_basis else r.recording_basis end,
    r.commercial_use_allowed,
    r.youtube_use_allowed,
    r.attribution_required,
    r.attribution_text,
    r.licence_terms_ref,
    r.licence_expires_on,
    r.updated_at
from track_rights r
cross join (values ('COMPOSITION'), ('RECORDING')) as s (scope);

insert into license_evidence (
    track_id, workspace_id, applies_to, kind, description, reference,
    added_by, added_by_id, created_at
)
select
    track_id, workspace_id, 'BOTH', kind, description, reference,
    added_by, coalesce(added_by_id, '00000000-0000-0000-0000-000000000000'), created_at
from rights_evidence;

with reset as (
    update tracks
    set rights_status = 'PENDING_REVIEW'
    where rights_status = 'APPROVED'
    returning id, workspace_id
)
insert into rights_events (
    track_id, workspace_id, event, from_status, to_status, actor, actor_id,
    comments, self_approved, created_at
)
select
    id, workspace_id, 'REVIEW_REQUIRED_BY_MIGRATION', 'APPROVED', 'PENDING_REVIEW',
    'system: migration 0006', '00000000-0000-0000-0000-000000000000',
    'Rights moved to scoped licences; this approval must be re-confirmed.', false, now()
from reset;