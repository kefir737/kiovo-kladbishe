#!/usr/bin/env python3
"""Copy kiovo_cms data MySQL (Docker) → PostgreSQL (host)."""
from __future__ import annotations

import os
import subprocess
import sys

import pymysql
import psycopg2
from psycopg2.extras import execute_values

TABLES = ["content_blocks", "site_settings", "gallery_images", "admin_users"]

PG_COLS = {
    "content_blocks": ["id", "key", "title", "content", "extra_data"],
    "site_settings": ["id", "key", "value"],
    "gallery_images": ["id", "title", "alt", "filename", "order", "is_active"],
    "admin_users": ["id", "username", "hashed_password", "is_active"],
}


def pg_col_sql(col: str) -> str:
    return f'"{col}"' if col == "order" else col


def pg_conn():
    url = os.environ.get("DATABASE_URL", "")
    if url.startswith("postgresql+psycopg2://"):
        url = url.replace("postgresql+psycopg2://", "postgresql://", 1)
    if url:
        return psycopg2.connect(url)
    return psycopg2.connect(
        host="localhost",
        user="kiovo",
        password=os.environ["KIOVO_DB_PASSWORD"],
        dbname="kiovo_cms",
    )


def mysql_conn(host: str):
    return pymysql.connect(
        host=host,
        user="root",
        password="kiovo2024",
        database="kiovo_cms",
        charset="utf8mb4",
        cursorclass=pymysql.cursors.DictCursor,
    )


def mysql_ip() -> str:
    return subprocess.check_output(
        ["docker", "inspect", "-f", "{{range .NetworkSettings.Networks}}{{.IPAddress}}{{end}}", "kiovo-db"],
        text=True,
    ).strip()


def create_pg_schema(cur) -> None:
    cur.execute(
        """
        DROP TABLE IF EXISTS gallery_images, content_blocks, site_settings, admin_users CASCADE;
        CREATE TABLE content_blocks (
            id SERIAL PRIMARY KEY, key VARCHAR(100) UNIQUE NOT NULL,
            title VARCHAR(500), content TEXT, extra_data TEXT);
        CREATE TABLE site_settings (
            id SERIAL PRIMARY KEY, key VARCHAR(100) UNIQUE NOT NULL, value TEXT);
        CREATE TABLE gallery_images (
            id SERIAL PRIMARY KEY, title VARCHAR(200), alt VARCHAR(255) DEFAULT '',
            filename VARCHAR(200) NOT NULL, "order" INTEGER DEFAULT 0, is_active BOOLEAN DEFAULT TRUE);
        CREATE TABLE admin_users (
            id SERIAL PRIMARY KEY, username VARCHAR(100) UNIQUE NOT NULL,
            hashed_password VARCHAR(200) NOT NULL, is_active BOOLEAN DEFAULT TRUE);
        """
    )


def mysql_col_sql(col: str) -> str:
    if col in ("order", "key"):
        return f"`{col}`"
    return col


def copy_table(mcur, pcur, table: str) -> int:
    cols = PG_COLS[table]
    mcur.execute(f"SELECT {', '.join(mysql_col_sql(c) for c in cols)} FROM `{table}`")
    rows = mcur.fetchall()
    if not rows:
        return 0
    pg_cols = ", ".join(pg_col_sql(c) for c in cols)
    values = [tuple(r[c] for c in cols) for r in rows]
    if table in ("gallery_images", "admin_users"):
        idx = cols.index("is_active")
        values = [tuple(bool(v[i]) if i == idx else v[i] for i in range(len(v))) for v in values]
    execute_values(pcur, f"INSERT INTO {table} ({pg_cols}) VALUES %s", values)
    pcur.execute(f"SELECT setval(pg_get_serial_sequence('{table}', 'id'), COALESCE(MAX(id), 1)) FROM {table}")
    return len(rows)


def main() -> int:
    host = mysql_ip()
    print(f"MySQL {host} → PostgreSQL kiovo_cms")
    my = mysql_conn(host)
    pg = pg_conn()
    try:
        with pg.cursor() as pcur:
            create_pg_schema(pcur)
            with my.cursor() as mcur:
                for table in TABLES:
                    n = copy_table(mcur, pcur, table)
                    print(f"  {table}: {n} rows")
            pcur.execute(
                "GRANT ALL PRIVILEGES ON ALL TABLES IN SCHEMA public TO kiovo; "
                "GRANT ALL PRIVILEGES ON ALL SEQUENCES IN SCHEMA public TO kiovo;"
            )
        pg.commit()
    except Exception:
        pg.rollback()
        raise
    finally:
        my.close()
        pg.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
