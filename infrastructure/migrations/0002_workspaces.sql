-- 0002_workspaces.sql
-- Workspaces and membership. user_id values are Supabase auth user IDs. There is no foreign
-- key to auth.users because that schema does not exist in the local Postgres.

create table workspaces (
    id uuid primary key default gen_random_uuid(),
    name varchar(120) not null,
    -- Set only for a user's personal workspace. The unique constraint guarantees one per user,
    -- even if two first requests arrive at the same moment.
    personal_owner_id uuid unique,
    created_by uuid not null,
    created_at timestamptz not null default now()
);

create table workspace_members (
    workspace_id uuid not null references workspaces (id),
    user_id uuid not null,
    role varchar(20) not null,
    created_at timestamptz not null default now(),
    primary key (workspace_id, user_id),
    constraint workspace_members_role_chk
        check (role in ('OWNER', 'PRODUCER', 'REVIEWER', 'PUBLISHER', 'VIEWER'))
);
create index ix_workspace_members_user_id on workspace_members (user_id);

-- Deny by default (ADR-0007): no policies, so only privileged connections can read these tables.
alter table workspaces enable row level security;
alter table workspace_members enable row level security;