#!/usr/bin/env bash
# Phase 2 cutover: kladbishe-kiovo.ru Docker → native (nginx + systemd + host PostgreSQL)
# Docker kiovo stack stays running for 48h rollback window.

set -euo pipefail

KIOVO_DIR="${KIOVO_DIR:-/opt/kladbishe/vps}"
ENV_FILE="${ENV_FILE:-$KIOVO_DIR/.env}"
STAMP="$(date +%Y%m%d-%H%M%S)"
LOG="/var/backups/vps-migration/phase2-kiovo-${STAMP}.log"

exec > >(tee -a "$LOG") 2>&1
echo "=== Phase 2 kiovo cutover $STAMP ==="

# ── 1. Backup ─────────────────────────────────────────────────────────────────
if [[ -f /opt/granite/vps/scripts/backup-databases.sh ]]; then
  bash /opt/granite/vps/scripts/backup-databases.sh
fi

# ── 2. MySQL → PostgreSQL ─────────────────────────────────────────────────────
bash "$KIOVO_DIR/vps/scripts/migrate-mysql-to-postgres.sh"

# ── 3. Native .env ────────────────────────────────────────────────────────────
if [[ ! -f "$ENV_FILE" ]]; then
  echo "Missing $ENV_FILE" >&2
  exit 1
fi
set -a
# shellcheck disable=SC1090
source "$ENV_FILE"
set +a
: "${KIOVO_DB_PASSWORD:?KIOVO_DB_PASSWORD required}"

grep -q '^KIOVO_DB_PASSWORD=' "$ENV_FILE" || echo "KIOVO_DB_PASSWORD=${KIOVO_DB_PASSWORD}" >> "$ENV_FILE"
grep -q '^DATABASE_URL=' "$ENV_FILE" || echo "DATABASE_URL=postgresql+psycopg2://kiovo:${KIOVO_DB_PASSWORD}@localhost:5432/kiovo_cms" >> "$ENV_FILE"
grep -q '^UPLOAD_DIR=' "$ENV_FILE" || echo "UPLOAD_DIR=/var/lib/kiovo/uploads" >> "$ENV_FILE"
sed -i "s|^DATABASE_URL=.*|DATABASE_URL=postgresql+psycopg2://kiovo:${KIOVO_DB_PASSWORD}@localhost:5432/kiovo_cms|" "$ENV_FILE"
sed -i 's|^UPLOAD_DIR=.*|UPLOAD_DIR=/var/lib/kiovo/uploads|' "$ENV_FILE"

# ── 4. Uploads ────────────────────────────────────────────────────────────────
mkdir -p /var/lib/kiovo/uploads
if [[ -d "$KIOVO_DIR/backend/uploads" ]]; then
  rsync -a "$KIOVO_DIR/backend/uploads/" /var/lib/kiovo/uploads/
fi
chown -R www-data:www-data /var/lib/kiovo/uploads

# ── 5. Frontend static ────────────────────────────────────────────────────────
cd "$KIOVO_DIR/frontend"
npm ci --frozen-lockfile
npm run build
mkdir -p /var/www/kladbishe-kiovo/html
rsync -a --delete dist/ /var/www/kladbishe-kiovo/html/

# ── 6. API venv + systemd ─────────────────────────────────────────────────────
if [[ ! -x /opt/kladbishe/venv/bin/uvicorn ]]; then
  python3 -m venv /opt/kladbishe/venv
fi
/opt/kladbishe/venv/bin/pip install -q -r "$KIOVO_DIR/backend/requirements.txt"
cp "$KIOVO_DIR/vps/systemd/kiovo-api.service" /etc/systemd/system/
systemctl daemon-reload
systemctl enable kiovo-api
systemctl restart kiovo-api

for i in 1 2 3 4 5 6 7 8 9 10; do
  curl -sf http://127.0.0.1:8102/api/content >/dev/null && break
  sleep 2
done
curl -sf http://127.0.0.1:8102/api/content >/dev/null

# ── 7. Switch nginx ───────────────────────────────────────────────────────────
SITES_AVAIL="/etc/nginx/sites-available/kladbishe-kiovo.ru"
cp -a "$SITES_AVAIL" "/var/backups/vps-migration/kladbishe-kiovo.ru.docker-${STAMP}.bak"
cp "$KIOVO_DIR/vps/nginx/kladbishe-kiovo-native.conf" "$SITES_AVAIL"
nginx -t
systemctl reload nginx

# ── 8. Smoke ──────────────────────────────────────────────────────────────────
echo "Smoke tests:"
curl -sf -o /dev/null -w "  https kladbishe-kiovo.ru: %{http_code}\n" https://kladbishe-kiovo.ru/
curl -sf -o /dev/null -w "  https /api/content: %{http_code}\n" https://kladbishe-kiovo.ru/api/content
curl -sf -o /dev/null -w "  https /admin: %{http_code}\n" https://kladbishe-kiovo.ru/admin

echo ""
echo "=== Phase 2 complete ==="
echo "Native: kiovo-api :8102, static /var/www/kladbishe-kiovo/html"
echo "Docker kiovo still running (rollback 48h)"
echo "Log: $LOG"
echo "Rollback: bash $KIOVO_DIR/vps/scripts/rollback-kiovo-docker.sh"
