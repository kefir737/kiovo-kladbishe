#!/usr/bin/env bash
# Continue phase2 after DB migration (steps 3–8).
set -euo pipefail

KIOVO_DIR="${KIOVO_DIR:-/opt/kladbishe/vps}"
ENV_FILE="${ENV_FILE:-$KIOVO_DIR/.env}"
STAMP="$(date +%Y%m%d-%H%M%S)"

set -a
# shellcheck disable=SC1090
source "$ENV_FILE"
set +a

mkdir -p /var/lib/kiovo/uploads
rsync -a "$KIOVO_DIR/backend/uploads/" /var/lib/kiovo/uploads/
chown -R www-data:www-data /var/lib/kiovo/uploads

cd "$KIOVO_DIR/frontend"
npm ci --frozen-lockfile
npm run build
mkdir -p /var/www/kladbishe-kiovo/html
rsync -a --delete dist/ /var/www/kladbishe-kiovo/html/

/opt/kladbishe/venv/bin/pip install -q -r "$KIOVO_DIR/backend/requirements.txt"
cp "$KIOVO_DIR/vps/systemd/kiovo-api.service" /etc/systemd/system/
systemctl daemon-reload
systemctl enable kiovo-api
systemctl restart kiovo-api

for i in $(seq 1 10); do
  curl -sf http://127.0.0.1:8102/api/content >/dev/null && break
  sleep 2
done
curl -sf http://127.0.0.1:8102/api/content >/dev/null

SITES_AVAIL="/etc/nginx/sites-available/kladbishe-kiovo.ru"
cp -a "$SITES_AVAIL" "/var/backups/vps-migration/kladbishe-kiovo.ru.docker-${STAMP}.bak"
cp "$KIOVO_DIR/vps/nginx/kladbishe-kiovo-native.conf" "$SITES_AVAIL"
nginx -t && systemctl reload nginx

curl -sf -o /dev/null -w "home:%{http_code} api:%{http_code} admin:%{http_code}\n" \
  https://kladbishe-kiovo.ru/ \
  https://kladbishe-kiovo.ru/api/content \
  https://kladbishe-kiovo.ru/admin

echo "Phase 2 cutover finished."
