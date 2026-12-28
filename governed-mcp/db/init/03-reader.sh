#!/bin/bash
# Runs once, after 02-schema.sql: gives the audit-api role read-only access to audit_log.
set -euo pipefail

psql -v ON_ERROR_STOP=1 --username "$POSTGRES_USER" --dbname "$POSTGRES_DB" \
  --set=audit_name="$POSTGRES_AUDIT_USER" <<'EOSQL'
GRANT CONNECT ON DATABASE :"DBNAME" TO :"audit_name";
GRANT USAGE ON SCHEMA public TO :"audit_name";
GRANT SELECT ON TABLE audit_log TO :"audit_name";
ALTER ROLE :"audit_name" SET default_transaction_read_only = on;
EOSQL
