-- 0013_track_removal_and_tags.sql
-- Removing a track (ADR-0026). The row and its history stay as proof of what was done; the track
-- leaves the library and its audio files are erased from storage.

alter table tracks
    add column removed_at timestamptz,
    add column removed_by varchar(120),
    add column removed_by_id uuid,
    add column removal_reason varchar(20),
    add column removal_note text,
    -- Null on a removed track means that erasing its files has not succeeded yet.
    add column audio_erased_at timestamptz;

alter table tracks
    add constraint tracks_removal_reason_chk
        check (removal_reason in ('COPYRIGHT', 'DUPLICATE', 'MISTAKE', 'OTHER')),
    add constraint tracks_removal_chk
        check (
            (removed_at is null) = (removed_by is null)
            and (removed_at is null) = (removed_by_id is null)
            and (removed_at is null) = (removal_reason is null)
            and (removed_at is not null or (removal_note is null and audio_erased_at is null))
        );

-- Finds other tracks with the same recording.
create index ix_media_assets_sha256 on media_assets (workspace_id, sha256);

-- What the file says about itself. Never proof of anything.
alter table media_assets add column tags jsonb;
