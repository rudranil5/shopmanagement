"""Verify the packaged direct TiDB reporting connection without inserting rows."""
from __future__ import annotations

import os
import ssl
from pathlib import Path

import pymysql
import sales_summary


def main() -> int:
    app_data = Path(os.getenv("APPDATA", Path.home())) / "ShopTill"
    config_path = app_data / "config.ini"
    try:
        settings = sales_summary._read_config(config_path)
    except Exception as exc:
        print(f"TiDB build settings are incomplete: {exc}")
        return 2
    if settings is None:
        print("TiDB reporting is not enabled in this build.")
        return 2

    tls = ssl.create_default_context(cafile=settings.get("ssl_ca", "").strip() or None)
    tls.minimum_version = ssl.TLSVersion.TLSv1_2
    tls.check_hostname = True
    tls.verify_mode = ssl.CERT_REQUIRED
    conn = None
    try:
        print(f"Connecting to {settings.get('host')}:{settings.get('port', 4000)} ...")
        conn = pymysql.connect(
            host=settings.get("host").strip(), port=int(settings.get("port", 4000)),
            user=settings.get("user").strip(), password=settings.get("password"),
            database=settings.get("database").strip(), charset="utf8mb4",
            connect_timeout=10, read_timeout=10, write_timeout=10, ssl=tls,
        )
        with conn.cursor() as cur:
            cur.execute("SELECT VERSION(), DATABASE()")
            version, database = cur.fetchone()
            cur.execute("SHOW TABLES LIKE 'monthly_sales_summary'")
            summary_exists = cur.fetchone() is not None
            cur.execute("SHOW TABLES LIKE 'application_logs'")
            logs_exists = cur.fetchone() is not None
            cur.execute("SHOW COLUMNS FROM monthly_sales_summary LIKE 'client_id'")
            summary_client_id = cur.fetchone() is not None
            cur.execute("SHOW COLUMNS FROM application_logs LIKE 'client_id'")
            logs_client_id = cur.fetchone() is not None
        print("TLS connection successful.")
        print(f"TiDB version: {version}")
        print(f"Database: {database}")
        print(f"monthly_sales_summary: {'OK' if summary_exists else 'MISSING'}")
        print(f"application_logs: {'OK' if logs_exists else 'MISSING'}")
        print(f"client_id columns: {'OK' if summary_client_id and logs_client_id else 'MISSING'}")
        return 0 if summary_exists and logs_exists and summary_client_id and logs_client_id else 3
    except Exception as exc:
        print(f"Connection test failed: {type(exc).__name__}: {exc}")
        print("Check TiDB user, password, firewall and TLS settings.")
        return 1
    finally:
        if conn is not None:
            conn.close()


if __name__ == "__main__":
    raise SystemExit(main())
