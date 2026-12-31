-- 0011_agent_runs.sql
-- What paid AI calls need (ADR-0020, ADR-0024).

-- One row for every readable reply from an AI model: what was asked, what came back and what it
-- cost. A call with no reply has no row; its reserved cost stays on the job stage.

create table agent_runs (
    id bigint generated always as identity primary key,
    workspace_id uuid not null,
    job_id uuid not null,
    stage varchar(40) not null,
    attempt integer not null,
    model varchar(120) not null,
    messages jsonb not null,
    answer text,
    -- Null when the provider did not report them.
    input_tokens integer,
    output_tokens integer,
    cost_aud numeric(12, 6) not null,
    created_at timestamptz not null default now(),
    constraint agent_runs_job_fk
        foreign key (workspace_id, job_id) references production_jobs (workspace_id, id),
    constraint agent_runs_stage_fk
        foreign key (job_id, stage, attempt) references job_stages (job_id, stage, attempt),
    constraint agent_runs_tokens_chk check (input_tokens >= 0 and output_tokens >= 0),
    constraint agent_runs_cost_chk check (cost_aud >= 0)
);
create index ix_agent_runs_job on agent_runs (workspace_id, job_id);

-- Deny by default (ADR-0007): no policies.
alter table agent_runs enable row level security;

-- A busy service can ask us to wait. The job is not picked up again before this time.
alter table production_jobs add column run_after timestamptz;
