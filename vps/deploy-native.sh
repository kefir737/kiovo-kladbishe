#!/usr/bin/env bash
# Native deploy for kladbishe-kiovo.ru (after cutover from Docker).

set -euo pipefail

KIOVO_DIR="${KIOVO_DIR:-/opt/kladbishe/vps}"
VENV_DIR="${VENV_DIR:-/opt/kladbishe/venv}"
STATIC_DIR="${STATIC_DIR:-/var/www/kladbishe-kiovo/html}"

cd "$KIOVO_DIR"
git fetch origin main
git reset --hard origin/main

cd frontend
npm ci --frozen-lockfile
npm run build

mkdir -p "$STATIC_DIR"
rsync -a --delete dist/ "$STATIC_DIR/"

"$VENV_DIR/bin/pip" install -r "$KIOVO_DIR/backend/requirements.txt" -q
systemctl restart kiovo-api
nginx -t && systemctl reload nginx

echo "Kiovo native deploy OK"
