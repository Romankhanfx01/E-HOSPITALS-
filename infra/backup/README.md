# Backup and restore

pgBackRest full + incremental + WAL archiving is configured for production in a later
sub-phase. Local development uses Compose named volumes and is **not** a backup.
Never restore production data into development or UAT without approved de-identification.
