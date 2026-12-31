-- 0010_job_leases.sql
-- What the worker needs to run jobs safely (ADR-0022).

-- A running stage holds a lease that its worker keeps renewing. If the worker dies, the lease
-- runs out and the stage can be marked FAILED and tried again.
alter table job_stages add column lease_expires_at timestamptz;
alter table job_stages add constraint job_stages_lease_chk
    check (status <> 'PROCESSING' or lease_expires_at is not null);

-- How often a person has retried the job. Each retry grants a fresh set of attempts.
alter table production_jobs add column retries integer not null default 0;
alter table production_jobs add constraint production_jobs_retries_chk check (retries >= 0);

-- PIPELINE_CHECK exercises the whole path without any AI or paid call.
alter table production_jobs drop constraint production_jobs_kind_chk;
alter table production_jobs add constraint production_jobs_kind_chk
    check (kind in ('PLAYLIST_PLAN', 'PIPELINE_CHECK'));

-- The worker looks for unfinished jobs every few seconds.
create index ix_production_jobs_runnable on production_jobs (created_at)
    where status in ('PENDING', 'APPROVED', 'PROCESSING');
