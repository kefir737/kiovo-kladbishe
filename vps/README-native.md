# Native deploy (без Docker)

## Фаза 0 (без даунтайма)

```bash
sudo bash vps/scripts/setup-host-postgres.sh

python3 -m venv /opt/kladbishe/venv
/opt/kladbishe/venv/bin/pip install -r backend/requirements.txt
sudo cp vps/systemd/kiovo-api.service /etc/systemd/system/
sudo systemctl daemon-reload
# НЕ enable/start до cutover
```

`.env` (native, не активен пока Docker prod):

```bash
KIOVO_DB_PASSWORD=...
DATABASE_URL=postgresql+psycopg2://kiovo:${KIOVO_DB_PASSWORD}@localhost:5432/kiovo_cms
UPLOAD_DIR=/var/lib/kiovo/uploads
```

## Cutover (фаза 2)

1. `bash vps/scripts/migrate-mysql-to-postgres.sh`
2. Копировать uploads → `/var/lib/kiovo/uploads`
3. `bash vps/deploy-native.sh`
4. `systemctl enable --now kiovo-api`
5. Symlink nginx native config, reload
6. Docker kiovo — fallback 48 ч

## Откат

Вернуть `kladbishe-kiovo.ru.conf` (proxy :8082), `docker compose up -d`, stop kiovo-api.
