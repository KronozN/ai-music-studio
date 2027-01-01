-- 0016_playlist_backgrounds.sql
-- The picture behind a playlist's videos, with its rights (ADR-0029). The newest row is current.

create table playlist_backgrounds (
    id bigint generated always as identity primary key,
    workspace_id uuid not null,
    playlist_id uuid not null,
    storage_path varchar(500) not null unique,
    file_name varchar(120) not null,
    content_type varchar(100) not null,
    size_bytes integer not null,
    sha256 varchar(64) not null,
    width integer not null,
    height integer not null,
    basis varchar(20) not null,
    source_ref varchar(2000) not null,
    attribution_text varchar(1000),
    -- The person who added it confirmed commercial use and use on YouTube.
    use_confirmed boolean not null,
    status varchar(20) not null default 'PENDING_REVIEW',
    added_by varchar(120) not null,
    added_by_id uuid not null,
    created_at timestamptz not null default now(),
    removed_at timestamptz,
    erased_at timestamptz,
    constraint playlist_backgrounds_workspace_id_id_key unique (workspace_id, id),
    constraint playlist_backgrounds_playlist_fk
        foreign key (workspace_id, playlist_id) references playlists (workspace_id, id),
    constraint playlist_backgrounds_type_chk check (content_type in ('image/png', 'image/jpeg')),
    constraint playlist_backgrounds_size_chk
        check (size_bytes > 0 and size_bytes <= 10485760 and width > 0 and height > 0),
    constraint playlist_backgrounds_sha256_chk check (sha256 ~ '^[0-9a-f]{64}$'),
    constraint playlist_backgrounds_basis_chk
        check (basis in ('PUBLIC_DOMAIN', 'LICENSED', 'OWNED', 'PROVIDER_TERMS')),
    constraint playlist_backgrounds_confirmed_chk check (use_confirmed),
    constraint playlist_backgrounds_status_chk
        check (status in ('PENDING_REVIEW', 'APPROVED', 'REJECTED')),
    constraint playlist_backgrounds_erased_chk check (erased_at is null or removed_at is not null)
);
create index ix_playlist_backgrounds_playlist on playlist_backgrounds (workspace_id, playlist_id);

-- Who did what, append-only.
create table playlist_background_events (
    id bigint generated always as identity primary key,
    workspace_id uuid not null,
    background_id bigint not null,
    event varchar(20) not null,
    actor varchar(120) not null,
    actor_id uuid not null,
    comments text,
    self_approved boolean not null default false,
    created_at timestamptz not null default now(),
    constraint playlist_background_events_background_fk
        foreign key (workspace_id, background_id)
        references playlist_backgrounds (workspace_id, id),
    constraint playlist_background_events_event_chk
        check (event in ('ADDED', 'APPROVED', 'REJECTED', 'REVOKED', 'REMOVED'))
);
create index ix_playlist_background_events_background
    on playlist_background_events (workspace_id, background_id);
create trigger playlist_background_events_append_only
    before update or delete on playlist_background_events
    for each row execute function forbid_modification();

-- Which picture a video shows. Null: the plain background.
alter table render_requests
    add column background_id bigint,
    add constraint render_requests_background_fk
        foreign key (workspace_id, background_id)
        references playlist_backgrounds (workspace_id, id);

-- Deny by default (ADR-0007): no policies.
alter table playlist_backgrounds enable row level security;
alter table playlist_background_events enable row level security;
