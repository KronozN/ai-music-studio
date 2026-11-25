-- 0004_verified_actors.sql
-- Audit rows record the verified user's ID. The existing text columns (actor, added_by,
-- requested_by) become display labels.
--
-- Rows written before this migration used an unverified X-Actor string and cannot be mapped to
-- a real user, so their ID stays NULL. The NOT VALID checks below enforce the ID on every NEW
-- row while leaving those old rows untouched.

alter table rights_events add column actor_id uuid;
alter table rights_events add column self_approved boolean not null default false;
alter table rights_events add constraint rights_events_actor_id_chk
    check (actor_id is not null) not valid;

alter table rights_evidence add column added_by_id uuid;
alter table rights_evidence add constraint rights_evidence_added_by_id_chk
    check (added_by_id is not null) not valid;

alter table render_requests add column requested_by_id uuid;
alter table render_requests add constraint render_requests_requested_by_id_chk
    check (requested_by_id is not null) not valid;