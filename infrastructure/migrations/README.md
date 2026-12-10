# Migrations

- Files are named `NNNN_description.sql` and applied in order by `pnpm db:migrate`.
- Forward-only: fix mistakes with a new migration.
- Never edit a migration that has been applied. The runner records a checksum and refuses to continue if it changes.
- One logical change per file. Each file runs in a single transaction.
- Two files share the prefix `0002` (`0002_playlists_updates_at`, `0002_workspaces`). They are applied in name order and are already recorded by name in existing databases, so do not renumber them. Give each new migration the next unused number.
