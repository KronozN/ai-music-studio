-- 0015_preview_renders.sql
-- Preview videos made by the worker (ADR-0028). Requests from before this have no job.

alter table production_jobs drop constraint production_jobs_kind_chk;
alter table production_jobs
    add constraint production_jobs_kind_chk
        check (kind in ('PLAYLIST_PLAN', 'PIPELINE_CHECK', 'AUDIO_CHECK', 'RENDER_PREVIEW'));

alter table render_requests
    add column job_id uuid unique,
    add column storage_path varchar(500) unique,
    -- Links to the audio files and to the place for the video, valid for two hours. Secret.
    add column links jsonb,
    -- Set when a track in the video was removed. The video is erased and never shown again.
    add column withdrawn_at timestamptz,
    add constraint render_requests_job_fk
        foreign key (workspace_id, job_id) references production_jobs (workspace_id, id),
    add constraint render_requests_job_chk
        check ((job_id is null) = (storage_path is null) and (job_id is null) = (links is null));
