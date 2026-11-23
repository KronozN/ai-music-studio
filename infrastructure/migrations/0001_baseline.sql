-- 0001_baseline.sql
-- Schema as of Phase 0 (playlists, tracks, rights register, render requests).
-- Rule: never edit this file after it has been applied anywhere. Add a new migration.

create table playlists (
    id uuid primary key default gen_random_uuid(),
    name varchar(120) not null,
    description text,
    genres jsonb not null,
    target_duration_minutes integer not null,
    mood varchar(80),
    status varchar(20) not null default 'DRAFT',
    created_at timestamptz not null default now(),
    constraint playlists_duration_chk check (target_duration_minutes between 30 and 60)
);

create table tracks (
    id uuid primary key default gen_random_uuid(),
    title varchar(200) not null,
    source_type varchar(20) not null,
    artist_or_provider varchar(200),
    source_url varchar(2000),
    duration_seconds integer,
    rights_status varchar(20) not null default 'PENDING',
    created_at timestamptz not null default now(),
    constraint tracks_source_type_chk
        check (source_type in ('AI_GENERATED', 'PUBLIC_DOMAIN', 'LICENSED')),
    constraint tracks_rights_status_chk
        check (rights_status in ('PENDING', 'PENDING_REVIEW', 'APPROVED', 'REJECTED')),
    constraint tracks_duration_chk check (duration_seconds is null or duration_seconds > 0)
);
create index ix_tracks_rights_status on tracks (rights_status);

create table track_rights (
    track_id uuid primary key references tracks (id),
    composition_basis varchar(20) not null default 'UNKNOWN',
    recording_basis varchar(20) not null default 'UNKNOWN',
    commercial_use_allowed boolean,
    youtube_use_allowed boolean,
    attribution_required boolean not null default false,
    attribution_text text,
    licence_terms_ref varchar(500),
    licence_expires_on date,
    updated_at timestamptz not null default now(),
    constraint track_rights_bases_chk check (
        composition_basis in ('UNKNOWN', 'PUBLIC_DOMAIN', 'LICENSED', 'OWNED', 'PROVIDER_TERMS')
        and recording_basis in ('UNKNOWN', 'PUBLIC_DOMAIN', 'LICENSED', 'OWNED', 'PROVIDER_TERMS')
    )
);

create table rights_evidence (
    id integer generated always as identity primary key,
    track_id uuid not null references tracks (id),
    kind varchar(30) not null,
    description varchar(500) not null,
    reference varchar(2000) not null,
    added_by varchar(120) not null,
    created_at timestamptz not null default now(),
    constraint rights_evidence_kind_chk check (kind in (
        'LICENCE_DOCUMENT', 'PROVIDER_TERMS_SNAPSHOT', 'PURCHASE_RECEIPT',
        'SOURCE_PAGE', 'CORRESPONDENCE', 'OTHER'
    ))
);
create index ix_rights_evidence_track_id on rights_evidence (track_id);

create table rights_events (
    id integer generated always as identity primary key,
    track_id uuid not null references tracks (id),
    event varchar(30) not null,
    from_status varchar(20),
    to_status varchar(20) not null,
    actor varchar(120) not null,
    comments text,
    created_at timestamptz not null default now()
);
create index ix_rights_events_track_id on rights_events (track_id);

create table playlist_tracks (
    playlist_id uuid not null references playlists (id),
    track_id uuid not null references tracks (id),
    position integer not null,
    added_at timestamptz not null default now(),
    primary key (playlist_id, track_id),
    constraint playlist_tracks_position_chk check (position >= 1)
);
create index ix_playlist_tracks_order on playlist_tracks (playlist_id, position);

create table render_requests (
    id uuid primary key default gen_random_uuid(),
    playlist_id uuid not null references playlists (id),
    render_type varchar(10) not null,
    status varchar(20) not null default 'QUEUED',
    manifest jsonb not null,
    requested_by varchar(120) not null,
    created_at timestamptz not null default now(),
    constraint render_requests_type_chk check (render_type in ('PREVIEW', 'FINAL'))
);
create index ix_render_requests_playlist_id on render_requests (playlist_id);

-- Audit tables are append-only: any UPDATE or DELETE is rejected by the database itself.
create function forbid_modification() returns trigger
language plpgsql as $$
begin
    raise exception '% is append-only', tg_table_name;
end;
$$;

create trigger rights_events_append_only
    before update or delete on rights_events
    for each row execute function forbid_modification();

create trigger rights_evidence_append_only
    before update or delete on rights_evidence
    for each row execute function forbid_modification();