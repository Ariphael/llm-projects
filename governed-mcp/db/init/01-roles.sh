#!/bin/bash
# Runs once, as the postgres OS user, when the pgdata volume is first initialised.
# Creates the login roles for the MCP server and audit-api. Variables come from compose.yaml.
set -euo pipefail

psql -v ON_ERROR_STOP=1 --username "$POSTGRES_USER" --dbname "$POSTGRES_DB" \
  --set=mcp_name="$POSTGRES_MCP_USER" \
  --set=mcp_pass="$POSTGRES_MCP_PWD" \
  --set=audit_name="$POSTGRES_AUDIT_USER" \
  --set=audit_pass="$POSTGRES_AUDIT_PWD" <<'EOSQL'
SELECT format('CREATE ROLE %I WITH LOGIN PASSWORD %L', :'mcp_name', :'mcp_pass')
WHERE NOT EXISTS (SELECT FROM pg_catalog.pg_roles WHERE rolname = :'mcp_name')
\gexec

SELECT format('CREATE ROLE %I WITH LOGIN PASSWORD %L', :'audit_name', :'audit_pass')
WHERE NOT EXISTS (SELECT FROM pg_catalog.pg_roles WHERE rolname = :'audit_name')
\gexec
EOSQL
