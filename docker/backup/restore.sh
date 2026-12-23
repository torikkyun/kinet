#!/bin/sh
# Restore one dump written by backup.sh. Short drill:
#
#   1. Stop writers so nothing connects while the schema is replaced:
#        docker compose -f docker/compose.prod.yml stop api worker
#   2. Restore from inside the backup container, which already mounts the dumps
#      and has PGHOST/PGUSER/PGPASSWORD from compose.prod.yml:
#      --no-deps: without it `migrate` runs first and blocks a rollback to older code.
#        docker compose -f docker/compose.prod.yml run --rm --no-deps --entrypoint sh \
#          backup -c 'sh /usr/local/bin/restore.sh /backup/kinet-<stamp>.dump'
#      Or call this file directly, with the same variables set:
#        PGHOST=localhost PGUSER=kinet_owner PGPASSWORD=... PGDATABASE=kinet \
#          sh docker/backup/restore.sh /path/to/kinet-<stamp>.dump
#   3. Start the stack again and check GET https://<domain>/api/v1/health.
#
# The archive is first rendered to SQL, so a corrupt dump fails before touching
# the database. The restore then replaces schema public inside one transaction:
# success leaves exactly the dump's objects, and any error rolls the whole
# schema back. --no-owner keeps objects owned by the restoring role
# (kinet_owner); ACLs for kinet_app and the audit triggers are in the dump.
#
# Sessions and unused links in a dump may have been revoked after it was taken,
# so the same transaction ends every session and cancels every open invitation
# and password reset. Everyone signs in again; resend open invitations. Accounts
# disabled and godmode revoked after the dump are active again. Redo those with
# psql before step 3, because the web app needs the api service:
#   UPDATE app_user SET status = 'disabled' WHERE email = '...';
#   UPDATE app_user SET is_godmode = false WHERE email = '...';
# Passwords changed after the dump are the old ones again.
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

sql=$(mktemp)
trap 'rm -f "$sql"' EXIT
db=${PGDATABASE:-postgres}

if ! pg_restore --clean --if-exists --no-owner --file="$sql" "$dump"; then
    echo "restore: could not read $dump; database untouched" >&2
    exit 1
fi

echo "restore: restoring $dump into $db"
{
    echo "DROP SCHEMA IF EXISTS public CASCADE;"
    echo "CREATE SCHEMA public;"
    echo "GRANT USAGE ON SCHEMA public TO PUBLIC;"
    cat "$sql"
    # Older dumps may lack these tables: 0002 adds the first two, 0003 the last.
    cat <<'SQL'
DO $$
BEGIN
    IF to_regclass('public.user_session') IS NOT NULL THEN
        DELETE FROM public.user_session;
        UPDATE public.password_reset_token SET used_at = now() WHERE used_at IS NULL;
    END IF;
    IF to_regclass('public.invitation') IS NOT NULL THEN
        UPDATE public.invitation SET used_at = now() WHERE used_at IS NULL;
    END IF;
END
$$;
SQL
} | psql --single-transaction -v ON_ERROR_STOP=1 --dbname="$db"
echo "restore: done"
