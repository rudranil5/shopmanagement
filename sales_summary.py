"""Best-effort monthly Dokaan reporting to TiDB Cloud.

This module never raises upload errors into the billing/UI flow. Configure the
[cloud_reporting] section in the active per-user config.ini.
"""
from __future__ import annotations

import configparser
import hashlib
import json
import logging
import os
import re
import uuid
from datetime import date, datetime, timedelta
from pathlib import Path

import pymysql
import pymysql.cursors

LOG = logging.getLogger("Dokaan.CloudReporting")


def _month_bounds(month: date):
    start = month.replace(day=1)
    if start.month == 12:
        end = start.replace(year=start.year + 1, month=1)
    else:
        end = start.replace(month=start.month + 1)
    return start, end


def _client_id(app_data: Path) -> str:
    path = app_data / "client_id.txt"
    try:
        value = path.read_text(encoding="utf-8").strip()
        if value:
            return value
    except OSError:
        pass
    value = str(uuid.uuid4())
    tmp = path.with_suffix(".tmp")
    tmp.write_text(value, encoding="utf-8")
    try:
        os.chmod(tmp, 0o600)
    except OSError:
        pass
    tmp.replace(path)
    return value


def _read_config(config_path: Path):
    cfg = configparser.ConfigParser(interpolation=None)
    if not cfg.read(config_path, encoding="utf-8"):
        raise RuntimeError(f"Configuration file not found: {config_path}")
    if not cfg.has_section("cloud_reporting"):
        return None
    section = cfg["cloud_reporting"]
    if section.getboolean("enabled", fallback=False) is not True:
        return None
    required = ("host", "user", "password", "database")
    missing = [key for key in required if not section.get(key, "").strip()]
    if missing:
        raise ValueError("Missing cloud_reporting settings: " + ", ".join(missing))
    return section


def _connect(section):
    ssl_ca = section.get("ssl_ca", "").strip()
    ssl_config = {"ca": ssl_ca, "check_hostname": True} if ssl_ca else {"check_hostname": True}
    return pymysql.connect(
        host=section.get("host"),
        port=section.getint("port", fallback=4000),
        user=section.get("user"),
        password=section.get("password"),
        database=section.get("database"),
        charset="utf8mb4",
        connect_timeout=8,
        read_timeout=12,
        write_timeout=12,
        cursorclass=pymysql.cursors.DictCursor,
        autocommit=False,
        ssl=ssl_config,
    )


def _monthly_values(local_db, report_month: date):
    start, end = _month_bounds(report_month)
    sales = local_db.query(
        """SELECT COUNT(DISTINCT b.id) AS total_bills,
                  COALESCE(SUM(CASE WHEN p.item_mode='loose_weight' THEN si.sell * si.qty / 100 ELSE si.sell * si.qty END), 0) AS total_sales,
                  COALESCE(SUM(si.qty), 0) AS total_units,
                  COALESCE(SUM(CASE WHEN p.item_mode='loose_weight' THEN (si.sell - si.buy) * si.qty / 100 ELSE (si.sell - si.buy) * si.qty END), 0) AS estimated_profit
           FROM bills b JOIN sale_items si ON si.bill_id = b.id
           JOIN batch_view p ON p.id = si.batch_id
           WHERE b.created >= %s AND b.created < %s""",
        (start, end),
    )[0]
    stock = local_db.query("SELECT COALESCE(SUM(qty_left), 0) AS current_stock FROM batches")[0]
    return {
        "total_bills": int(sales["total_bills"] or 0),
        "total_sales": sales["total_sales"] or 0,
        "total_units": int(sales["total_units"] or 0),
        "estimated_profit": sales["estimated_profit"] or 0,
        "total_stock_in": int(stock["current_stock"] or 0),
    }


def _previous_month(today=None):
    today = today or date.today()
    first = today.replace(day=1)
    return first - timedelta(days=1)


def _upload_monthly(local_db, conn, client_id: str, app_data: Path):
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
    with conn.cursor() as cur:
        cur.execute(
            """INSERT INTO monthly_sales_summary
               (client_id, report_month, total_bills, total_sales, total_units,
                estimated_profit, total_stock_in, uploaded_at)
               VALUES (%s,%s,%s,%s,%s,%s,%s,CURRENT_TIMESTAMP)
               ON DUPLICATE KEY UPDATE total_bills=VALUES(total_bills),
                 total_sales=VALUES(total_sales), total_units=VALUES(total_units),
                 estimated_profit=VALUES(estimated_profit), total_stock_in=VALUES(total_stock_in),
                 uploaded_at=CURRENT_TIMESTAMP""",
            (client_id, month_text, values["total_bills"], values["total_sales"],
             values["total_units"], values["estimated_profit"], values["total_stock_in"]),
        )
    conn.commit()
    state["uploaded_month"] = month_text
    state_path.write_text(json.dumps(state, indent=2), encoding="utf-8")
    try:
        os.chmod(state_path, 0o600)
    except OSError:
        pass
    LOG.info("Monthly sales summary uploaded for %s", month_text)
    return True


def _safe_log_lines(log_path: Path, limit=50):
    try:
        lines = log_path.read_text(encoding="utf-8", errors="replace").splitlines()[-limit:]
    except OSError:
        return ""
    # Basic secret scrubbing before sending diagnostic text to a third party.
    scrubbed = []
    patterns = [
        (re.compile(r"(?i)(password\s*[=:]\s*)[^\s,;]+"), r"\1[REDACTED]"),
        (re.compile(r"(?i)(token\s*[=:]\s*)[^\s,;]+"), r"\1[REDACTED]"),
        (re.compile(r"(?i)(secret\s*[=:]\s*)[^\s,;]+"), r"\1[REDACTED]"),
    ]
    for line in lines:
        for pattern, replacement in patterns:
            line = pattern.sub(replacement, line)
        scrubbed.append(line[:2000])
    return "\n".join(scrubbed)


def _upload_logs(conn, client_id: str, log_path: Path):
    content = _safe_log_lines(log_path, 50)
    if not content:
        return False
    digest = hashlib.sha256((client_id + "\n" + content).encode("utf-8")).hexdigest()
    with conn.cursor() as cur:
        cur.execute(
            """INSERT INTO application_logs (client_id, log_batch_id, log_content)
               VALUES (%s,%s,%s)
               ON DUPLICATE KEY UPDATE log_batch_id=VALUES(log_batch_id)""",
            (client_id, digest, content),
        )
    conn.commit()
    LOG.info("Diagnostic log batch uploaded (last 50 lines)")
    return True


def run_uploads(local_db, app_data: Path, config_path: Path, log_path: Path):
    """Attempt uploads; failures are logged locally and deliberately swallowed."""
    conn = None
    try:
        section = _read_config(config_path)
        if section is None:
            return
        client_id = _client_id(app_data)
        conn = _connect(section)
        _upload_monthly(local_db, conn, client_id, app_data)
        _upload_logs(conn, client_id, log_path)
    except Exception:
        LOG.exception("Cloud reporting upload failed; Dokaan will continue normally")
    finally:
        if conn is not None:
            try:
                conn.close()
            except Exception:
                pass
