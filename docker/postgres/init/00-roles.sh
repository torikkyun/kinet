#!/bin/sh
# Creates the two Postgres roles Kinet uses. Runs once, when the data directory
# is empty.  Table-level GRANTs live in the Alembic migration, not here.
set -eu

psql -v ON_ERROR_STOP=1 --username "$POSTGRES_USER" --dbname "$POSTGRES_DB" <<-EOSQL
    CREATE ROLE kinet_owner LOGIN PASSWORD '${KINET_OWNER_PASSWORD}';
    CREATE ROLE kinet_app LOGIN PASSWORD '${KINET_APP_PASSWORD}';
    ALTER SCHEMA public OWNER TO kinet_owner;
    GRANT CREATE ON DATABASE "${POSTGRES_DB}" TO kinet_owner;
    GRANT USAGE ON SCHEMA public TO kinet_app;
EOSQL
