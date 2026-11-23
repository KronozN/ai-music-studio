-- 0002_playlists_updated_at.sql
alter table playlists
    add column updated_at timestamptz not null default now();