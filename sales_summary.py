"""Privacy-limited monthly reporting from a local Dokaan database to TiDB Cloud.

Only aggregate monthly figures and a short, scrubbed diagnostic-log tail are sent.
Individual bills, customer details, product names, barcodes and the local database
are never uploaded by this module.
"""
from __future__ import annotations

import configparser
import hashlib
import json
import logging
import os
import re
import ssl
import subprocess
import uuid
from datetime import date, timedelta
from pathlib import Path

import pymysql
import pymysql.cursors

LOG = logging.getLogger("Dokaan.CloudReporting")


def _harden_file(path: Path):
    """Best-effort OS user-only permissions."""
    try:
        if os.name == "nt":
            user = os.environ.get("USERNAME")
            if user:
                subprocess.run(
                    ["icacls", str(path), "/inheritance:r", "/grant:r", f"{user}:F",
                     "/grant:r", "*S-1-5-18:F"],
                    capture_output=True,
                    timeout=10,
                    creationflags=0x08000000,
                )
        else:
            os.chmod(path, 0o600)
    except OSError:
        pass


def _month_bounds(month: date):
    start = month.replace(day=1)
    if start.month == 12:
        end = start.replace(year=start.year + 1, month=1)
    else:
        end = start.replace(month=start.month + 1)
    return start, end


def _write_private_text(path: Path, text: str):
    tmp = path.with_suffix(".tmp")
    tmp.write_text(text, encoding="utf-8")
    _harden_file(tmp)
    tmp.replace(path)
    _harden_file(path)


def _app_id(app_data: Path) -> str:
    """Keep a stable, random ID for this installation; do not use shop/customer data."""
    app_data.mkdir(parents=True, exist_ok=True)
    path = app_data / "app_id.txt"
    try:
        value = path.read_text(encoding="utf-8").strip()
        if value:
            return value
    except OSError:
        pass
    legacy_path = app_data / "client_id.txt"
    try:
        legacy_value = legacy_path.read_text(encoding="utf-8").strip()
        if legacy_value:
            _write_private_text(path, legacy_value)
            return legacy_value
    except OSError:
        pass
    value = str(uuid.uuid4())
    _write_private_text(path, value)
    return value


def ensure_app_id(app_data: Path) -> str:
    """Create or migrate the persistent installation ID during application startup."""
    return _app_id(app_data)


def _read_config(config_path: Path):
    """Use packaged build settings first; customers never configure config.ini."""
    try:
        import cloud_settings
        built = {
            "enabled": bool(getattr(cloud_settings, "ENABLED", False)),
            "host": str(getattr(cloud_settings, "HOST", "")),
            "port": int(getattr(cloud_settings, "PORT", 4000)),
            "user": str(getattr(cloud_settings, "USER", "")),
            "password": str(getattr(cloud_settings, "PASSWORD", "")),
            "database": str(getattr(cloud_settings, "DATABASE", "dokaan")),
            "ssl_ca": str(getattr(cloud_settings, "SSL_CA", "")),
        }
    except Exception:
        built = {"enabled": False}

    if built.get("enabled"):
        missing = [key for key in ("host", "user", "password", "database")
                   if not str(built.get(key, "")).strip()]
        if missing:
            raise ValueError(
                "TiDB build credentials missing: " + ", ".join(missing)
                + ". Set the GitHub Actions TIDB_PASSWORD secret before building."
            )
        return built

    cfg = configparser.ConfigParser(interpolation=None)
    if config_path.exists():
        cfg.read(config_path, encoding="utf-8")
    if not cfg.has_section("cloud_reporting"):
        return None
    section = cfg["cloud_reporting"]
    if not section.getboolean("enabled", fallback=False):
        return None
    required = ("host", "user", "password", "database")
    missing = [key for key in required if not section.get(key, "").strip()]
    if missing:
        raise ValueError("Missing cloud_reporting settings: " + ", ".join(missing))
    return section


def _connect(section):
    """Create a verified TLS connection (TiDB Cloud requires TLS)."""
    ca_path = str(section.get("ssl_ca", "")).strip() or None
    tls = ssl.create_default_context(cafile=ca_path)
    tls.minimum_version = ssl.TLSVersion.TLSv1_2
    tls.check_hostname = True
    tls.verify_mode = ssl.CERT_REQUIRED
    return pymysql.connect(
        host=str(section.get("host")).strip(),
        port=int(section.get("port", 4000)),
        user=str(section.get("user")).strip(),
        password=section.get("password"),
        database=str(section.get("database")).strip(),
        charset="utf8mb4",
        connect_timeout=10,
        read_timeout=15,
        write_timeout=15,
        cursorclass=pymysql.cursors.DictCursor,
        autocommit=False,
        ssl=tls,
    )


def _monthly_values(local_db, report_month: date):
    """Return numeric-only monthly aggregates with units and grams strictly separated."""
    start, end = _month_bounds(report_month)
    sales = local_db.query(
        """SELECT COUNT(DISTINCT b.id) AS total_bills,
                  COALESCE(SUM(CASE WHEN p.item_mode='loose_weight'
                       THEN si.sell * si.qty / 100 ELSE si.sell * si.qty END), 0) AS total_sales,
                  COALESCE(SUM(CASE WHEN p.item_mode='loose_weight' THEN 0 ELSE si.qty END), 0)
                       AS total_quantity_units,
                  COALESCE(SUM(CASE WHEN p.item_mode='loose_weight' THEN si.qty ELSE 0 END), 0)
                       AS total_weight_grams,
                  COALESCE(SUM(CASE WHEN p.item_mode='loose_weight'
                       THEN (si.sell - si.buy) * si.qty / 100
                       ELSE (si.sell - si.buy) * si.qty END), 0) AS estimated_profit
           FROM bills b
           JOIN sale_items si ON si.bill_id = b.id
           JOIN batch_view p ON p.id = si.batch_id
           WHERE b.created >= %s AND b.created < %s""",
        (start, end),
    )[0]
    stock_in = local_db.query(
        """SELECT
             COALESCE(SUM(CASE WHEN item_mode='loose_weight' THEN 0 ELSE qty END), 0)
                 AS stock_in_units,
             COALESCE(SUM(CASE WHEN item_mode='loose_weight' THEN qty ELSE 0 END), 0)
                 AS stock_in_grams
           FROM batch_view
           WHERE created >= %s AND created < %s""",
        (start, end),
    )[0]
    return {
        "total_bills": int(sales["total_bills"] or 0),
        "total_sales": sales["total_sales"] or 0,
        "total_quantity_units": int(sales["total_quantity_units"] or 0),
        "total_weight_grams": int(sales["total_weight_grams"] or 0),
        "estimated_profit": sales["estimated_profit"] or 0,
        "stock_in_units": int(stock_in["stock_in_units"] or 0),
        "stock_in_grams": int(stock_in["stock_in_grams"] or 0),
    }


def _previous_month(today=None):
    today = today or date.today()
    return today.replace(day=1) - timedelta(days=1)


def _has_weight_columns(conn) -> bool:
    """Detect optional columns from tidb_schema_update.sql."""
    with conn.cursor() as cur:
        cur.execute("SHOW COLUMNS FROM monthly_sales_summary")
        cols = {row["Field"] for row in cur.fetchall()}
    return "total_weight_grams" in cols and "total_stock_in_grams" in cols


def _upload_monthly(local_db, conn, app_id: str, app_data: Path):
    report_month = _previous_month()
    month_text = report_month.strftime("%Y-%m")
    state_path = app_data / "cloud_reporting_state.json"
    try:
        state = json.loads(state_path.read_text(encoding="utf-8")) if state_path.exists() else {}
    except (OSError, ValueError, TypeError):
        state = {}
    if state.get("uploaded_month") == month_text:
        return False

    values = _monthly_values(local_db, report_month)
    has_weights = _has_weight_columns(conn)
    with conn.cursor() as cur:
        if has_weights:
            cur.execute(
                """INSERT INTO monthly_sales_summary
                   (client_id, report_month, total_bills, total_sales,
                    total_units, total_weight_grams, estimated_profit,
                    total_stock_in, total_stock_in_grams, uploaded_at)
                   VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,CURRENT_TIMESTAMP)
                   ON DUPLICATE KEY UPDATE
                     total_bills=VALUES(total_bills),
                     total_sales=VALUES(total_sales),
                     total_units=VALUES(total_units),
                     total_weight_grams=VALUES(total_weight_grams),
                     estimated_profit=VALUES(estimated_profit),
                     total_stock_in=VALUES(total_stock_in),
                     total_stock_in_grams=VALUES(total_stock_in_grams),
                     uploaded_at=CURRENT_TIMESTAMP""",
                (
                    app_id,
                    month_text,
                    values["total_bills"],
                    values["total_sales"],
                    values["total_quantity_units"],
                    values["total_weight_grams"],
                    values["estimated_profit"],
                    values["stock_in_units"],
                    values["stock_in_grams"],
                ),
            )
        else:
            # Never add grams to pieces; run tidb_schema_update.sql to store weight columns.
            cur.execute(
                """INSERT INTO monthly_sales_summary
                   (client_id, report_month, total_bills, total_sales,
                    total_units, estimated_profit, total_stock_in, uploaded_at)
                   VALUES (%s,%s,%s,%s,%s,%s,%s,CURRENT_TIMESTAMP)
                   ON DUPLICATE KEY UPDATE
                     total_bills=VALUES(total_bills),
                     total_sales=VALUES(total_sales),
                     total_units=VALUES(total_units),
                     estimated_profit=VALUES(estimated_profit),
                     total_stock_in=VALUES(total_stock_in),
                     uploaded_at=CURRENT_TIMESTAMP""",
                (
                    app_id,
                    month_text,
                    values["total_bills"],
                    values["total_sales"],
                    values["total_quantity_units"],
                    values["estimated_profit"],
                    values["stock_in_units"],
                ),
            )
            LOG.info(
                "Uploaded piece counts only for %s (run tidb_schema_update.sql to also store grams)",
                month_text,
            )
    conn.commit()
    state["uploaded_month"] = month_text
    _write_private_text(state_path, json.dumps(state, indent=2))
    LOG.info("Monthly aggregate uploaded for %s", month_text)
    return True


def _safe_log_lines(log_path: Path, limit=50):
    try:
        lines = log_path.read_text(encoding="utf-8", errors="replace").splitlines()[-limit:]
    except OSError:
        return ""
    patterns = [
        (re.compile(r"(?i)(password\s*[=:]\s*)[^\s,;]+"), r"\1[REDACTED]"),
        (re.compile(r"(?i)(token\s*[=:]\s*)[^\s,;]+"), r"\1[REDACTED]"),
        (re.compile(r"(?i)(secret\s*[=:]\s*)[^\s,;]+"), r"\1[REDACTED]"),
        (re.compile(r"(?i)(api[_-]?key\s*[=:]\s*)[^\s,;]+"), r"\1[REDACTED]"),
    ]
    scrubbed = []
    for line in lines:
        for pattern, replacement in patterns:
            line = pattern.sub(replacement, line)
        scrubbed.append(line[:1500])
    return "\n".join(scrubbed)


def _upload_logs(conn, app_id: str, log_path: Path):
    content = _safe_log_lines(log_path, 50)
    if not content:
        return False
    digest = hashlib.sha256((app_id + "\n" + content).encode("utf-8")).hexdigest()
    with conn.cursor() as cur:
        cur.execute(
            """INSERT INTO application_logs (client_id, log_batch_id, log_content)
               VALUES (%s,%s,%s)
               ON DUPLICATE KEY UPDATE log_batch_id=VALUES(log_batch_id)""",
            (app_id, digest, content),
        )
    conn.commit()
    LOG.info("Scrubbed diagnostic log batch uploaded (last 50 lines)")
    return True


def run_uploads(local_db, app_data: Path, config_path: Path, log_path: Path):
    """Best-effort upload. Network/TiDB errors never stop billing or local stock."""
    conn = None
    try:
        section = _read_config(config_path)
        if section is None:
            return
        app_id = _app_id(app_data)
        conn = _connect(section)
        _upload_monthly(local_db, conn, app_id, app_data)
        _upload_logs(conn, app_id, log_path)
    except Exception:
        LOG.exception("TiDB reporting failed; Dokaan will continue using its local database")
    finally:
        if conn is not None:
            try:
                conn.close()
            except Exception:
                pass