-- 0014_audio_checks.sql
-- Jobs that measure a track's audio file (ADR-0027). Such a job is about one file, not a playlist.

alter table media_assets add constraint media_assets_workspace_id_id_key unique (workspace_id, id);

alter table production_jobs alter column playlist_id drop not null;
alter table production_jobs
    add column media_asset_id bigint,
    -- A link to that one file, valid for a few hours. The worker has no storage key of its own.
    add column source_url text,
    add constraint production_jobs_media_asset_fk
        foreign key (workspace_id, media_asset_id) references media_assets (workspace_id, id);

alter table production_jobs drop constraint production_jobs_kind_chk;
alter table production_jobs
    add constraint production_jobs_kind_chk
        check (kind in ('PLAYLIST_PLAN', 'PIPELINE_CHECK', 'AUDIO_CHECK')),
    add constraint production_jobs_target_chk
        check (
            (kind = 'AUDIO_CHECK') = (media_asset_id is not null)
            and (kind = 'AUDIO_CHECK') = (playlist_id is null)
            and (kind = 'AUDIO_CHECK') = (source_url is not null)
        );

create index ix_production_jobs_media_asset on production_jobs (workspace_id, media_asset_id)
    where media_asset_id is not null;
