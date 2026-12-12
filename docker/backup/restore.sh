#!/bin/sh
# Restore one dump written by backup.sh. Short drill:
#
#   1. Stop writers so nothing connects while the schema is replaced:
#        docker compose -f docker/compose.prod.yml stop api worker
#   2. Copy the backup out of the volume (or use this script inside the
#      backup container, which already mounts it):
#        docker compose -f docker/compose.prod.yml run --rm --entrypoint sh \
#          backup -c '/usr/local/bin/restore.sh /backup/kinet-<stamp>.dump'
#      The backup service has PGHOST/PGUSER/PGPASSWORD from compose.prod.yml;
#      this script also accepts them from the environment. For a manual run:
#        PGHOST=localhost PGUSER=kinet_owner PGPASSWORD=... PGDATABASE=kinet \
#          docker/backup/restore.sh /path/to/kinet-<stamp>.dump
#   3. Start the stack again and check GET https://<domain>/api/v1/health.
#
# --no-owner keeps objects owned by the restoring role (kinet_owner) even if the
# dump came from another cluster; ACLs for kinet_app stay in the dump.
set -eu

if [ "$#" -ne 1 ]; then
    echo "usage: $0 <dump file>" >&2
    exit 2
fi

dump=$1
if [ ! -f "$dump" ]; then
    echo "restore: no such dump: $dump" >&2
    exit 1
fi

echo "restore: restoring $dump into ${PGDATABASE:-$PGUSER}"
pg_restore --clean --if-exists --no-owner --dbname="${PGDATABASE:-postgres}" "$dump"
echo "restore: done"
