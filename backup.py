"""Encrypted backup and restore of the shop data (never includes user accounts)."""
import base64
import hashlib
import json
import os

from cryptography.fernet import Fernet, InvalidToken

import db
from strings import t

TABLES = ["products", "batches", "bills", "sale_items"]  # in the order they must be filled
ITERATIONS = 480_000


def _key(password, salt):
    return base64.urlsafe_b64encode(hashlib.pbkdf2_hmac("sha256", password.encode(), salt, ITERATIONS, 32))


def make_backup(password):
    data = {name: db.query(f"SELECT * FROM {name} ORDER BY 1") for name in TABLES}
    salt = os.urandom(16)
    token = Fernet(_key(password, salt)).encrypt(json.dumps(data, default=str).encode())
    return json.dumps({"app": "shoptill", "v": 1, "salt": base64.b64encode(salt).decode(),
                       "data": token.decode()}).encode()


def read_backup(blob, password):
    try:
        head = json.loads(blob)
        if head.get("app") != "shoptill":
            raise ValueError
        raw = Fernet(_key(password, base64.b64decode(head["salt"]))).decrypt(head["data"].encode())
        data = json.loads(raw)
        if set(data) != set(TABLES):
            raise ValueError
        return data
    except (ValueError, KeyError, TypeError, InvalidToken):
        raise ValueError(t("e_backup"))


def restore(data):
    """Replaces all stock, bills and sales with the backup, all or nothing."""
    allowed = {name: {r["Field"] for r in db.query(f"SHOW COLUMNS FROM {name}")} for name in TABLES}
    for name in TABLES:  # column names come from the file, so they are checked against the real tables
        for row in data[name]:
            if not set(row) <= allowed[name]:
                raise ValueError(t("e_backup"))
    with db.session() as cur:
        cur.execute("SET FOREIGN_KEY_CHECKS=0")
        for name in reversed(TABLES):
            cur.execute(f"DELETE FROM {name}")
        for name in TABLES:
            for row in data[name]:
                cols = list(row)
                cur.execute(f"INSERT INTO {name}({','.join(cols)}) VALUES({','.join(['%s'] * len(cols))})",
                            [row[c] for c in cols])
        cur.execute("SET FOREIGN_KEY_CHECKS=1")
