-- 0012_media_assets.sql
-- Audio files for tracks (ADR-0025). The files are in private storage; this holds where they are
-- and what was measured. Rows are never changed: the newest one is the track's current audio.

create table media_assets (
    id bigint generated always as identity primary key,
    workspace_id uuid not null,
    track_id uuid not null,
    kind varchar(20) not null default 'AUDIO',
    storage_path varchar(500) not null unique,
    file_name varchar(120) not null,
    content_type varchar(100) not null,
    size_bytes integer not null,
    sha256 varchar(64) not null,
    duration_ms integer not null,
    sample_rate integer not null,
    channels integer not null,
    added_by varchar(120) not null,
    added_by_id uuid not null,
    created_at timestamptz not null default now(),
    constraint media_assets_track_fk
        foreign key (workspace_id, track_id) references tracks (workspace_id, id),
    constraint media_assets_kind_chk check (kind in ('AUDIO')),
    constraint media_assets_type_chk
        check (content_type in ('audio/mpeg', 'audio/wav', 'audio/flac', 'audio/mp4')),
    constraint media_assets_size_chk check (size_bytes > 0 and size_bytes <= 52428800),
    constraint media_assets_sha256_chk check (sha256 ~ '^[0-9a-f]{64}$'),
    constraint media_assets_measures_chk
        check (duration_ms > 0 and sample_rate > 0 and channels > 0)
);
create index ix_media_assets_track on media_assets (workspace_id, track_id);

create trigger media_assets_append_only
    before update or delete on media_assets
    for each row execute function forbid_modification();

-- Deny by default (ADR-0007): no policies.
alter table media_assets enable row level security;
