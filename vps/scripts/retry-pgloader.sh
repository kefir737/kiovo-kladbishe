#!/usr/bin/env bash
set -euo pipefail

docker exec kiovo-db mysql -uroot -pkiovo2024 -e "ALTER USER 'root'@'%' IDENTIFIED WITH mysql_native_password BY 'kiovo2024'; FLUSH PRIVILEGES;"
bash /opt/kladbishe/vps/vps/scripts/migrate-mysql-to-postgres.sh

# Verify row counts
echo "MySQL counts:"
docker exec kiovo-db mysql -uroot -pkiovo2024 -N -e "SELECT 'content_blocks', COUNT(*) FROM kiovo_cms.content_blocks UNION SELECT 'gallery_images', COUNT(*) FROM kiovo_cms.gallery_images UNION SELECT 'admin_users', COUNT(*) FROM kiovo_cms.admin_users;"

echo "PostgreSQL counts:"
PGPASSWORD=KiovoPg2026Native psql -h localhost -U kiovo -d kiovo_cms -Atc "SELECT 'content_blocks', COUNT(*) FROM content_blocks UNION SELECT 'gallery_images', COUNT(*) FROM gallery_images UNION SELECT 'admin_users', COUNT(*) FROM admin_users;"
