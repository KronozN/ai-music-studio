-- 0007_drop_legacy_rights_tables.sql
-- music_licenses and license_evidence replaced these in 0005, and 0006 copied their data
-- across. Nothing reads or writes them any more. Their policies, indexes and foreign keys go
-- with them. No CASCADE: if anything unexpected still depends on them, this should fail loudly.

drop table rights_evidence;
drop table track_rights;