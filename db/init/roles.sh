#!/bin/bash
# The website's own database login, which can only read. Runs once, when the database is created.
set -euo pipefail

psql -v ON_ERROR_STOP=1 --username "$POSTGRES_USER" --dbname "$POSTGRES_DB" -v pw="$API_DB_PASSWORD" <<'SQL'
SELECT format('CREATE ROLE kampanj_api LOGIN PASSWORD %L', :'pw') \gexec
GRANT USAGE ON SCHEMA public TO kampanj_api;
ALTER DEFAULT PRIVILEGES IN SCHEMA public GRANT SELECT ON TABLES TO kampanj_api;
SQL
