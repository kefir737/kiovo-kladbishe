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
  echo "Installing pgloader ..."
  DEBIAN_FRONTEND=noninteractive apt-get install -y pgloader
fi

MYSQL_IP="$(docker inspect -f '{{range .NetworkSettings.Networks}}{{.IPAddress}}{{end}}' "$MYSQL_CONTAINER")"
if [[ -z "$MYSQL_IP" ]]; then
  echo "Could not resolve MySQL container IP" >&2
  exit 1
fi

echo "MySQL at ${MYSQL_IP}:3306 → PostgreSQL kiovo_cms ..."

LOAD_FILE="$(mktemp)"
cat > "$LOAD_FILE" <<EOF
LOAD DATABASE
  FROM mysql://root:kiovo2024@${MYSQL_IP}:3306/kiovo_cms
  INTO postgresql://kiovo:${KIOVO_DB_PASSWORD}@localhost/kiovo_cms
WITH include drop, create tables, create indexes, reset sequences
SET PostgreSQL PARAMETERS search_path TO 'public', work_mem to '16MB', maintenance_work_mem to '128MB';
EOF

pgloader "$LOAD_FILE"
rm -f "$LOAD_FILE"

sudo -u postgres psql -d kiovo_cms -c "GRANT ALL PRIVILEGES ON ALL TABLES IN SCHEMA public TO kiovo; GRANT ALL PRIVILEGES ON ALL SEQUENCES IN SCHEMA public TO kiovo; GRANT USAGE ON SCHEMA public TO kiovo;"

echo "MySQL → PostgreSQL migration complete."
