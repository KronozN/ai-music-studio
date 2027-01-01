-- 0017_protect_append_only_tables.sql
-- TRUNCATE does not fire row triggers, so it could still empty an append-only table.

create trigger rights_events_no_truncate
    before truncate on rights_events
    for each statement execute function forbid_modification();
create trigger license_evidence_no_truncate
    before truncate on license_evidence
    for each statement execute function forbid_modification();
create trigger approvals_no_truncate
    before truncate on approvals
    for each statement execute function forbid_modification();
create trigger media_assets_no_truncate
    before truncate on media_assets
    for each statement execute function forbid_modification();
create trigger playlist_background_events_no_truncate
    before truncate on playlist_background_events
    for each statement execute function forbid_modification();

-- The API already refuses an empty source; the database should as well.
alter table playlist_backgrounds
    add constraint playlist_backgrounds_source_chk check (btrim(source_ref) <> '');
