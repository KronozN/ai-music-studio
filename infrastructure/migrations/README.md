# Migrations

- Files are named `NNNN_description.sql` and applied in order by `pnpm db:migrate`.
- Forward-only: fix mistakes with a new migration.
- Never edit a migration that has been applied. The runner records a checksum and refuses to continue if it changes.
- One logical change per file. Each file runs in a single transaction.