#!/bin/sh
# Write one compressed pg_dump per day and keep the newest BACKUP_KEEP dumps
# (14 by default; a count, not days). The volume is on the same host as the
# database and disappears with `docker compose down -v`, so copy dumps off-host.
# Runs inside the `backup` service; PGHOST/PGUSER/PGPASSWORD/PGDATABASE come
# from docker/compose.prod.yml. Logs go to the container's stdout.
set -eu

BACKUP_DIR=${BACKUP_DIR:-/backup}
BACKUP_KEEP=${BACKUP_KEEP:-14}
INTERVAL_SECONDS=${INTERVAL_SECONDS:-86400}

mkdir -p "$BACKUP_DIR"

while :; do
    stamp=$(date -u +%Y%m%dT%H%M%SZ)
    dump="$BACKUP_DIR/kinet-$stamp.dump"

    if pg_dump --format=custom --no-owner --file="$dump"; then
        echo "backup: wrote $dump"
    else
        echo "backup: pg_dump failed, removing partial file; retrying in 60s" >&2
        rm -f "$dump"
        # Postgres may still be starting after a host or daemon restart, and a
        # daily retry would leave the instance without a backup.
        sleep 60
        continue
    fi

    # Delete anything older than the newest BACKUP_KEEP dumps.
    keep=$BACKUP_KEEP
    old=$(ls -1t "$BACKUP_DIR"/*.dump 2>/dev/null | tail -n "+$((keep + 1))" || true)
    if [ -n "$old" ]; then
        # shellcheck disable=SC2086 # filenames never contain spaces
        rm -f $old
        echo "backup: pruned dumps beyond the newest $keep"
    fi

    sleep "$INTERVAL_SECONDS"
done
