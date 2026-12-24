#!/bin/bash
set -euo pipefail

if [ -f "../.env" ]; then
  set -a
  source ../.env
  set +a
fi

MCP_ROLE_NAME="${POSTGRES_MCP_USER}"
MCP_ROLE_PWD="${POSTGRES_MCP_PWD}"
AUDIT_ROLE_NAME="${POSTGRES_AUDIT_USER}"
AUDIT_ROLE_PWD="${POSTGRES_AUDIT_PWD}"

sudo -u postgres psql -v ON_ERROR_STOP=1 \
  --dbname="${POSTGRES_DB_NAME}" \
  --set=mcp_name="${MCP_ROLE_NAME}" \
  --set=mcp_pass="${MCP_ROLE_PWD}" \
  --set=audit_name="${AUDIT_ROLE_NAME}" \
  --set=audit_pass="${AUDIT_ROLE_PWD}" <<EOSQL

  SELECT format('CREATE ROLE %I WITH LOGIN PASSWORD %L', :'mcp_name', :'mcp_pass')
  WHERE NOT EXISTS (SELECT FROM pg_catalog.pg_roles WHERE rolname = :'mcp_name')

  SELECT format('CREATE ROLE %I WITH LOGIN PASSWORD %L', :'audit_name', :'audit_pass')
  WHERE NOT EXISTS (SELECT FROM pg_catalog.pg_roles WHERE rolname = :'audit_name')
  \gexec
EOSQL