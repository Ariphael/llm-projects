#!/bin/bash
set -euo pipefail

if [ -f "../.env" ]; then
  set -a
  source ../.env
  set +a
fi

if [ -f "../audit-api/sql/create_reader_role.sql" ]; then
  sudo -u postgres psql -v ON_ERROR_STOP=1 \
    --dbname="${POSTGRES_DB_NAME}"
    -v user="${POSTGRES_USER}"
    -v pass="${POSTGRES_PWD}"
    -f "../audit-api/sql/create_Reader_role.sql"
else
  echo "file '../audit-api/sql/create_reader_role.sql' doesn't exist"
fi