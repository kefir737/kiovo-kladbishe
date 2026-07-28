#!/usr/bin/env bash
# MySQL (Docker) → PostgreSQL (host) via pgloader.
# Requires: apt install pgloader, kiovo-db container running.

set -euo pipefail

ENV_FILE="${ENV_FILE:-/opt/kladbishe/vps/.env}"
if [[ -f "$ENV_FILE" ]]; then
  set -a
  # shellcheck disable=SC1090
  source "$ENV_FILE"
  set +a
fi

: "${KIOVO_DB_PASSWORD:?Set KIOVO_DB_PASSWORD in $ENV_FILE}"

COMPOSE_DIR="${COMPOSE_DIR:-/opt/kladbishe/vps}"
BACKUP_DIR="${BACKUP_DIR:-/var/backups/vps-migration}"
STAMP="$(date +%Y%m%d-%H%M%S)"
mkdir -p "$BACKUP_DIR"

cd "$COMPOSE_DIR"
MYSQL_CONTAINER="$(docker compose ps -q db)"
if [[ -z "$MYSQL_CONTAINER" ]]; then
  echo "Kiovo MySQL container not running" >&2
  exit 1
fi

echo "MySQL dump backup ..."
docker exec "$MYSQL_CONTAINER" mysqldump -uroot -pkiovo2024 kiovo_cms > "$BACKUP_DIR/kiovo-mysql-${STAMP}.sql"
cp -a "$BACKUP_DIR/kiovo-mysql-${STAMP}.sql" "$BACKUP_DIR/kiovo-mysql-latest.sql"

if ! command -v pgloader >/dev/null 2>&1; then
  true  # optional; Python migrator used below
fi

MYSQL_IP="$(docker inspect -f '{{range .NetworkSettings.Networks}}{{.IPAddress}}{{end}}' kiovo-db 2>/dev/null || docker compose ps -q db | xargs docker inspect -f '{{range .NetworkSettings.Networks}}{{.IPAddress}}{{end}}')"
if [[ -z "$MYSQL_IP" ]]; then
  echo "Could not resolve MySQL container IP" >&2
  exit 1
fi

echo "MySQL ${MYSQL_IP}:3306 → PostgreSQL kiovo_cms (Python) ..."
set -a
# shellcheck disable=SC1090
source "$ENV_FILE"
set +a
export MYSQL_HOST="$MYSQL_IP"
/opt/kladbishe/venv/bin/python "$COMPOSE_DIR/vps/scripts/migrate-mysql-to-postgres.py"

sudo -u postgres psql -d kiovo_cms -c "GRANT ALL PRIVILEGES ON ALL TABLES IN SCHEMA public TO kiovo; GRANT ALL PRIVILEGES ON ALL SEQUENCES IN SCHEMA public TO kiovo; GRANT USAGE ON SCHEMA public TO kiovo;"

echo "MySQL → PostgreSQL migration complete."
