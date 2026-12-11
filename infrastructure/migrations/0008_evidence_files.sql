-- 0008_evidence_files.sql
-- Evidence can carry an uploaded file as well as, or instead of, a link or note.
-- Also adds database-level append-only protection that license_evidence never had
-- (the legacy rights_evidence table did) and gives approvals the same protection.

alter table license_evidence
    add column storage_path varchar(500),
    add column file_name varchar(120),
    add column content_type varchar(100),
    add column size_bytes integer,
    add column sha256 varchar(64);

alter table license_evidence alter column reference drop not null;

alter table license_evidence
    add constraint license_evidence_proof_chk
        check (reference is not null or storage_path is not null),
    add constraint license_evidence_file_cols_chk
        check (
            (storage_path is null) = (file_name is null)
            and (storage_path is null) = (content_type is null)
            and (storage_path is null) = (size_bytes is null)
            and (storage_path is null) = (sha256 is null)
        ),
    add constraint license_evidence_content_type_chk
        check (content_type is null
               or content_type in ('application/pdf', 'image/png', 'image/jpeg', 'text/plain')),
    add constraint license_evidence_size_chk
        check (size_bytes is null or (size_bytes > 0 and size_bytes <= 10485760)),
    add constraint license_evidence_sha256_chk
        check (sha256 is null or sha256 ~ '^[0-9a-f]{64}$');

create unique index ux_license_evidence_storage_path
    on license_evidence (storage_path) where storage_path is not null;

create trigger license_evidence_append_only
    before update or delete on license_evidence
    for each row execute function forbid_modification();

create trigger approvals_append_only
    before update or delete on approvals
    for each row execute function forbid_modification();