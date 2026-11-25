-- 0003_tenancy.sql
-- Scope every application table to a workspace and enable row-level security.

-- Existing rows have no workspace to belong to, so refuse to run on non-empty tables.
do $$
begin
    if exists (select 1 from playlists) or exists (select 1 from tracks) then
        raise exception
            '0003_tenancy needs empty application tables. Local development: run pnpm infra:reset, then pnpm db:migrate';
    end if;
end
$$;

-- Parents -------------------------------------------------------------------------------
alter table playlists add column workspace_id uuid not null references workspaces (id);
alter table tracks add column workspace_id uuid not null references workspaces (id);

-- Targets for the composite foreign keys below.
alter table playlists add constraint playlists_workspace_id_id_key unique (workspace_id, id);
alter table tracks add constraint tracks_workspace_id_id_key unique (workspace_id, id);

create index ix_playlists_workspace_created on playlists (workspace_id, created_at desc);
create index ix_tracks_workspace_created on tracks (workspace_id, created_at desc);

-- Children: each row must live in the same workspace as the row it points to --------------
alter table track_rights add column workspace_id uuid not null;
alter table track_rights drop constraint if exists track_rights_track_id_fkey;
alter table track_rights add constraint track_rights_track_fk
    foreign key (workspace_id, track_id) references tracks (workspace_id, id);

alter table rights_evidence add column workspace_id uuid not null;
alter table rights_evidence drop constraint if exists rights_evidence_track_id_fkey;
alter table rights_evidence add constraint rights_evidence_track_fk
    foreign key (workspace_id, track_id) references tracks (workspace_id, id);

alter table rights_events add column workspace_id uuid not null;
alter table rights_events drop constraint if exists rights_events_track_id_fkey;
alter table rights_events add constraint rights_events_track_fk
    foreign key (workspace_id, track_id) references tracks (workspace_id, id);

alter table playlist_tracks add column workspace_id uuid not null;
alter table playlist_tracks drop constraint if exists playlist_tracks_playlist_id_fkey;
alter table playlist_tracks drop constraint if exists playlist_tracks_track_id_fkey;
alter table playlist_tracks add constraint playlist_tracks_playlist_fk
    foreign key (workspace_id, playlist_id) references playlists (workspace_id, id);
alter table playlist_tracks add constraint playlist_tracks_track_fk
    foreign key (workspace_id, track_id) references tracks (workspace_id, id);

alter table render_requests add column workspace_id uuid not null;
alter table render_requests drop constraint if exists render_requests_playlist_id_fkey;
alter table render_requests add constraint render_requests_playlist_fk
    foreign key (workspace_id, playlist_id) references playlists (workspace_id, id);

-- Row-level security: deny by default (ADR-0007). No policies exist, so only privileged
-- connections (the API and this migration runner) can read or write.
alter table playlists enable row level security;
alter table tracks enable row level security;
alter table track_rights enable row level security;
alter table rights_evidence enable row level security;
alter table rights_events enable row level security;
alter table playlist_tracks enable row level security;
alter table render_requests enable row level security;
alter table schema_migrations enable row level security;