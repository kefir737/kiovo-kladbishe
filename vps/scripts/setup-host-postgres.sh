#!/usr/bin/env bash
# Phase 0: create host PostgreSQL role/database for kiovo (empty DB, no downtime).

set -euo pipefail

ENV_FILE="${ENV_FILE:-/opt/kladbishe/vps/.env}"
if [[ -f "$ENV_FILE" ]]; then
  set -a
  # shellcheck disable=SC1090
  source "$ENV_FILE"
  set +a
fi

: "${KIOVO_DB_PASSWORD:?Set KIOVO_DB_PASSWORD in $ENV_FILE}"

if ! sudo -u postgres psql -tc "SELECT 1 FROM pg_roles WHERE rolname='kiovo'" | grep -q 1; then
  sudo -u postgres psql -c "CREATE USER kiovo WITH PASSWORD '${KIOVO_DB_PASSWORD}';"
  echo "Created role kiovo"
else
  echo "Role kiovo already exists"
fi

if ! sudo -u postgres psql -tc "SELECT 1 FROM pg_database WHERE datname='kiovo_cms'" | grep -q 1; then
  sudo -u postgres psql -c "CREATE DATABASE kiovo_cms OWNER kiovo;"
  echo "Created database kiovo_cms"
else
  echo "Database kiovo_cms already exists"
fi

sudo -u postgres psql -c "GRANT ALL PRIVILEGES ON DATABASE kiovo_cms TO kiovo;"

echo "Host PostgreSQL ready for kiovo (run migrate-mysql-to-postgres.sh before cutover)"
