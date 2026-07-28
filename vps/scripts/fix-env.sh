#!/usr/bin/env bash
# Ensure kiovo PostgreSQL user has ASCII password (pgloader requirement).
set -euo pipefail

ENV_FILE="${ENV_FILE:-/opt/kladbishe/vps/.env}"
NEW_PASS="${KIOVO_PG_PASSWORD:-KiovoPg2026Native}"

sudo -u postgres psql -c "ALTER USER kiovo WITH PASSWORD '${NEW_PASS}';"

cat > "$ENV_FILE" <<EOF
KIOVO_DB_PASSWORD=${NEW_PASS}
DATABASE_URL=postgresql+psycopg2://kiovo:${NEW_PASS}@localhost:5432/kiovo_cms
UPLOAD_DIR=/var/lib/kiovo/uploads
EOF

echo "kiovo .env updated with ASCII password"
