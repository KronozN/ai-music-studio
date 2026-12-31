-- 0009_production_jobs.sql
-- Production jobs and their stages (ADR-0008, ADR-0020). Postgres is the source of truth for
-- job state; the queue only carries messages. The status names and the transitions between
-- them live in ams_core.jobs. These checks are the last line of defence.

create table production_jobs (
    id uuid primary key default gen_random_uuid(),
    workspace_id uuid not null references workspaces (id),
    playlist_id uuid not null,
    kind varchar(30) not null,
    status varchar(20) not null default 'PENDING',
    -- Sent by the caller, so a repeated request finds the first job instead of adding another.
    idempotency_key varchar(80) not null,
    -- Every job states its spending limit. There is no "unlimited".
    cost_cap_aud numeric(10, 2) not null,
    error text,
    requested_by varchar(120) not null,
    requested_by_id uuid not null,
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now(),
    finished_at timestamptz,
    constraint production_jobs_workspace_id_id_key unique (workspace_id, id),
    constraint production_jobs_idempotency_key unique (workspace_id, idempotency_key),
    constraint production_jobs_playlist_fk
        foreign key (workspace_id, playlist_id) references playlists (workspace_id, id),
    constraint production_jobs_kind_chk check (kind in ('PLAYLIST_PLAN')),
    constraint production_jobs_status_chk
        check (status in ('PENDING', 'PROCESSING', 'PENDING_REVIEW', 'APPROVED',
                          'REJECTED', 'COMPLETED', 'FAILED', 'CANCELLED')),
    constraint production_jobs_finished_chk
        check ((status in ('COMPLETED', 'FAILED', 'REJECTED', 'CANCELLED'))
               = (finished_at is not null)),
    constraint production_jobs_cost_cap_chk check (cost_cap_aud >= 0)
);
create index ix_production_jobs_workspace_created
    on production_jobs (workspace_id, created_at desc);
create index ix_production_jobs_playlist on production_jobs (workspace_id, playlist_id);

create table job_stages (
    id bigint generated always as identity primary key,
    workspace_id uuid not null,
    job_id uuid not null,
    stage varchar(40) not null,
    attempt integer not null,
    status varchar(20) not null default 'PROCESSING',
    output jsonb,
    error text,
    cost_aud numeric(12, 6) not null default 0,
    started_at timestamptz not null default now(),
    finished_at timestamptz,
    constraint job_stages_job_fk
        foreign key (workspace_id, job_id) references production_jobs (workspace_id, id),
    constraint job_stages_attempt_key unique (job_id, stage, attempt),
    constraint job_stages_attempt_chk check (attempt > 0),
    constraint job_stages_status_chk
        check (status in ('PROCESSING', 'COMPLETED', 'FAILED', 'CANCELLED')),
    constraint job_stages_finished_chk
        check ((status = 'PROCESSING') = (finished_at is null)),
    constraint job_stages_cost_chk check (cost_aud >= 0)
);
-- A redelivered message must not run a stage twice at once, or redo one that has completed.
create unique index ux_job_stages_live
    on job_stages (job_id, stage) where status in ('PROCESSING', 'COMPLETED');

-- Deny by default (ADR-0007): no policies.
alter table production_jobs enable row level security;
alter table job_stages enable row level security;
