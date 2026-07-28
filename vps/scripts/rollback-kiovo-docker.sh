#!/usr/bin/env bash
# Rollback kiovo to Docker (within 48h fallback window)

set -euo pipefail

KIOVO_DIR="${KIOVO_DIR:-/opt/kladbishe/vps}"
BAK="$(ls -t /var/backups/vps-migration/kladbishe-kiovo.ru.docker-*.bak 2>/dev/null | head -1)"

systemctl stop kiovo-api || true
systemctl disable kiovo-api || true

if [[ -n "$BAK" && -f "$BAK" ]]; then
  cp -a "$BAK" /etc/nginx/sites-available/kladbishe-kiovo.ru
else
  echo "No nginx backup found — restore manually" >&2
  exit 1
fi
nginx -t && systemctl reload nginx

cd "$KIOVO_DIR"
docker compose up -d --force-recreate

echo "Rollback to Docker kiovo complete."
