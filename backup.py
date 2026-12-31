"""Pure-Python encrypted backup and restore for Dokaan (no mysqldump/mysql CLI required)."""
import base64
import hashlib
import json
import os
import secrets
import tempfile
import zlib
from datetime import date, datetime, timedelta
from decimal import Decimal
from pathlib import Path

from cryptography.fernet import Fernet, InvalidToken

import db

MIN_PASSWORD_LEN = 3
SHOP_TABLES = ["products", "batches", "bills", "sale_items"]  # parent-before-child FK order
AUTH_TABLES = ["app_users", "audit_logs"]
TABLES = SHOP_TABLES  # kept for backward compatibility
ALL_TABLES = SHOP_TABLES + AUTH_TABLES
ITERATIONS = 480_000


def _bn_mode():
    try:
        import strings
        return strings.LANG == 1
    except Exception:
        return False


def validate_password(password):
    """Enforce the minimum 3-character password rule (rejects empty/whitespace-only)."""
    if (
        not isinstance(password, str)
        or len(password) < MIN_PASSWORD_LEN
        or len(password.strip()) < MIN_PASSWORD_LEN
    ):
        raise ValueError(
            "পাসওয়ার্ড অন্তত ৩ অক্ষরের হতে হবে।"
            if _bn_mode()
            else f"Password must be at least {MIN_PASSWORD_LEN} characters long."
        )


def _key(password, salt):
    return base64.urlsafe_b64encode(
        hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, ITERATIONS, 32)
    )


def _json_default(value):
    if isinstance(value, Decimal):
        return str(value)
    if isinstance(value, datetime):
        return value.strftime("%Y-%m-%d %H:%M:%S")
    if isinstance(value, date):
        return value.strftime("%Y-%m-%d")
    if isinstance(value, timedelta):
        return str(value)
    if isinstance(value, (bytes, bytearray)):
        return {"__bytes__": base64.b64encode(bytes(value)).decode("ascii")}
    raise TypeError(f"Unsupported value type in backup: {type(value).__name__}")


def _decode_value(value):
    if isinstance(value, dict) and set(value.keys()) == {"__bytes__"} and isinstance(value["__bytes__"], str):
        return base64.b64decode(value["__bytes__"])
    return value


def _bad_backup_error():
    return (
        "ব্যাকআপ খোলা যাচ্ছে না। পাসওয়ার্ড ভুল হতে পারে, ফাইলটি নষ্ট হতে পারে অথবা এটি Dokaan-এর ব্যাকআপ নয়।"
        if _bn_mode()
        else "Could not open the backup: wrong password, damaged file, or not a valid Dokaan backup."
    )


def _legacy_sql_error():
    return (
        "এটি পুরোনো mysqldump ফরম্যাটের (STBAK1) ব্যাকআপ। পিওর-পাইথন রিস্টোর শুধু নতুন ফরম্যাটের ব্যাকআপ সাপোর্ট করে; "
        "এই ফাইলটি রিস্টোর করতে mysql / mariadb কমান্ড-লাইন টুল প্রয়োজন।"
        if _bn_mode()
        else (
            "This is an older mysqldump-format (STBAK1) backup. "
            "Pure-Python restore supports JSON-encrypted backups only; "
            "restoring this legacy file requires the mysql / mariadb CLI client."
        )
    )


def make_backup(password, include_users=True, _enforce_min_len=True):
    """Export database tables to an encrypted, zlib-compressed JSON envelope (pure Python)."""
    if _enforce_min_len:
        validate_password(password)
    elif not isinstance(password, str) or not password:
        raise ValueError("Backup password cannot be empty.")

    tables = list(ALL_TABLES) if include_users else list(SHOP_TABLES)
    data = {name: db.query(f"SELECT * FROM `{name}` ORDER BY 1") for name in tables}

    payload_json = json.dumps(
        data,
        default=_json_default,
        separators=(",", ":"),
        ensure_ascii=False,
        allow_nan=False,
    ).encode("utf-8")
    compressed = zlib.compress(payload_json, level=6)

    salt = secrets.token_bytes(16)
    token = Fernet(_key(password, salt)).encrypt(compressed)
    envelope = {
        "app": "dokaan",
        "v": 2,
        "format": "pure-python-json-fernet",
        "compressed": True,
        "tables": tables,
        "created_at": datetime.now().strftime("%Y-%m-%dT%H:%M:%S"),
        "salt": base64.b64encode(salt).decode("ascii"),
        "data": token.decode("ascii"),
    }
    return json.dumps(envelope, separators=(",", ":")).encode("utf-8")


def write_backup_file(path, blob):
    """Write backup bytes atomically and restrict file permissions to the OS user."""
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = None
    try:
        with tempfile.NamedTemporaryFile(
            prefix=f".{target.name}.",
            suffix=".tmp",
            dir=str(target.parent),
            delete=False,
        ) as fh:
            tmp_path = Path(fh.name)
            fh.write(blob)
            fh.flush()
            os.fsync(fh.fileno())
        os.replace(str(tmp_path), str(target))
        tmp_path = None
    finally:
        if tmp_path is not None:
            tmp_path.unlink(missing_ok=True)
    db.harden(target)
    return target


def read_backup(blob, password):
    """Decrypt and validate a v2 (dokaan) or legacy v1 (shoptill) pure-Python backup."""
    if not isinstance(blob, (bytes, bytearray)) or not blob:
        raise ValueError(_bad_backup_error())
    if bytes(blob[:6]) == b"STBAK1":
        raise ValueError(_legacy_sql_error())

    try:
        head = json.loads(blob.decode("utf-8"))
        if not isinstance(head, dict):
            raise ValueError
        app = head.get("app")
        version = head.get("v", 1)
        if app not in ("dokaan", "shoptill") or version not in (1, 2):
            raise ValueError

        salt = base64.b64decode(head["salt"])
        if len(salt) != 16:
            raise ValueError
        raw = Fernet(_key(password, salt)).decrypt(head["data"].encode("ascii"))
        if head.get("compressed"):
            raw = zlib.decompress(raw)
        data = json.loads(raw.decode("utf-8"))
        if not isinstance(data, dict):
            raise ValueError

        keys = set(data.keys())
        if version == 1:
            if keys != set(SHOP_TABLES):
                raise ValueError
        else:
            if not (set(SHOP_TABLES) <= keys <= set(ALL_TABLES)):
                raise ValueError
            if "tables" in head and set(head["tables"]) != keys:
                raise ValueError

        for name in keys:
            rows = data[name]
            if not isinstance(rows, list) or not all(isinstance(r, dict) for r in rows):
                raise ValueError
        return data
    except (ValueError, KeyError, TypeError, UnicodeDecodeError, zlib.error, InvalidToken):
        raise ValueError(_bad_backup_error())


def restore(data):
    """Replace backed-up tables atomically in one transaction (always restores FK checks)."""
    if not isinstance(data, dict):
        raise ValueError(_bad_backup_error())
    target_tables = [name for name in ALL_TABLES if name in data]
    if not (set(SHOP_TABLES) <= set(target_tables)):
        raise ValueError(_bad_backup_error())

    # Prevent restoring an app_users snapshot that leaves zero active administrators.
    if "app_users" in target_tables:
        users = data["app_users"]
        has_active_admin = any(
            r.get("role") == "admin" and bool(r.get("is_active"))
            for r in users
        )
        if not has_active_admin:
            raise ValueError(
                "এই ব্যাকআপে কোনো সক্রিয় অ্যাডমিন অ্যাকাউন্ট নেই, তাই রিস্টোর বাতিল করা হয়েছে।"
                if _bn_mode()
                else "This backup contains no active administrator account, so restore was cancelled."
            )

    # Validate every column name against the live schema BEFORE modifying any data.
    allowed = {
        name: {r["Field"] for r in db.query(f"SHOW COLUMNS FROM `{name}`")}
        for name in target_tables
    }
    for name in target_tables:
        for row in data[name]:
            if not isinstance(row, dict) or not row or not (set(row.keys()) <= allowed[name]):
                raise ValueError(_bad_backup_error())

    with db.session() as cur:
        cur.execute("SET FOREIGN_KEY_CHECKS=0")
        try:
            for name in reversed(target_tables):
                cur.execute(f"DELETE FROM `{name}`")
            for name in target_tables:
                rows = data[name]
                if not rows:
                    continue
                i = 0
                while i < len(rows):
                    cols = list(rows[i].keys())
                    col_key = tuple(cols)
                    batch_vals = []
                    while i < len(rows) and tuple(rows[i].keys()) == col_key:
                        batch_vals.append(tuple(_decode_value(rows[i][c]) for c in cols))
                        i += 1
                    col_sql = ", ".join(f"`{c}`" for c in cols)
                    placeholders = ", ".join(["%s"] * len(cols))
                    cur.executemany(f"INSERT INTO `{name}` ({col_sql}) VALUES ({placeholders})", batch_vals)
        finally:
            try:
                cur.execute("SET FOREIGN_KEY_CHECKS=1")
            except Exception:
                pass
    return target_tables
