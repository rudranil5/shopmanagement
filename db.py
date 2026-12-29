"""All MySQL access for Shop Till."""
import configparser
import os
import sys
from decimal import Decimal
from contextlib import contextmanager
from pathlib import Path

import pymysql
import pymysql.cursors
import strings  # used by database error messages in compatible builds

BASE = Path(sys.executable if getattr(sys, "frozen", False) else __file__).resolve().parent
APP_DATA = Path(os.getenv("APPDATA", Path.home())) / "ShopTill"
APP_DATA.mkdir(parents=True, exist_ok=True)
CONFIG_FILE = APP_DATA / "config.ini"
CURRENT_USER_ID = None


def settings():
    cfg = configparser.ConfigParser(interpolation=None)
    if not cfg.read(CONFIG_FILE, encoding="utf-8"):
        raise RuntimeError(f"config.ini was not found at {CONFIG_FILE}.")
    s = cfg["mysql"]
    return dict(host=s["host"], port=s.getint("port"), user=s["user"], password=s["password"],
                charset="utf8mb4", cursorclass=pymysql.cursors.DictCursor), s["database"]


@contextmanager
def session(use_db=True):
    """One transaction: saved if everything works, undone if anything fails."""
    args, name = settings()
    if use_db:
        args["database"] = name
    con = pymysql.connect(**args)
    cur = con.cursor()
    try:
        yield cur
        con.commit()
    except Exception:
        con.rollback()
        raise
    finally:
        cur.close()
        con.close()


HINTS = {1045: "Wrong user or password in config.ini, or that user was never created (README step 3).",
         2003: "MySQL/MariaDB is not running, or host or port in config.ini is wrong.",
         1044: "That user has no rights on the database. Run the GRANT lines from README step 3.",
         1698: "That user cannot log in with a password. Use the 'shop' user from README step 3, not root."}

PCODE = "CONCAT('P', LPAD(p.product_id, 5, '0'))"  # the Product ID as shown to people, e.g. P00007


def code(n):
    return f"P{int(n):05d}"


class BarcodeTaken(Exception):
    """The barcode already belongs to a product. args = (product ID, name)."""


def _prefix(text):
    return text.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%"


def init():
    try:
        _init()
    except pymysql.err.OperationalError as e:
        raise RuntimeError(f"{HINTS.get(e.args[0], '')}\n[{e.args[0]}] {e.args[1]}".strip())


def _init():
    name = settings()[1]
    if not name.isidentifier():
        raise RuntimeError("Database name may use only letters, numbers and _.")
    # The database must be created by the installer/admin. The app account
    # should only receive privileges scoped to this database.
    with session() as cur:
        cur.execute("""CREATE TABLE IF NOT EXISTS products(
            product_id INT AUTO_INCREMENT PRIMARY KEY, barcode VARCHAR(64) NULL UNIQUE,
            name VARCHAR(150) NOT NULL, category VARCHAR(80), company VARCHAR(120),
            weight DECIMAL(10,3) NULL, unit VARCHAR(10), item_mode VARCHAR(16) NOT NULL DEFAULT 'regular', reorder INT NOT NULL DEFAULT 5,
            created DATETIME DEFAULT CURRENT_TIMESTAMP, INDEX(name))""")
        cur.execute("""CREATE TABLE IF NOT EXISTS batches(
            id INT AUTO_INCREMENT PRIMARY KEY, product_id INT NOT NULL,
            supplier VARCHAR(120), invoice_no VARCHAR(60), batch_code VARCHAR(40) NOT NULL,
            serial_no VARCHAR(80), qty INT NOT NULL, qty_left INT NOT NULL,
            buy DECIMAL(10,2) NOT NULL, mrp DECIMAL(10,2) NOT NULL, sell DECIMAL(10,2) NOT NULL,
            expiry DATE NULL, remarks VARCHAR(500), created DATETIME DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY(product_id) REFERENCES products(product_id))""")
        cur.execute("""CREATE TABLE IF NOT EXISTS bills(
            id INT AUTO_INCREMENT PRIMARY KEY, created DATETIME DEFAULT CURRENT_TIMESTAMP,
            customer VARCHAR(100), pay_mode VARCHAR(20),
            mrp_total DECIMAL(12,2) NOT NULL, total DECIMAL(12,2) NOT NULL)""")
        cur.execute("""CREATE TABLE IF NOT EXISTS sale_items(
            id INT AUTO_INCREMENT PRIMARY KEY, bill_id INT NOT NULL, batch_id INT NOT NULL,
            qty INT NOT NULL, buy DECIMAL(10,2), mrp DECIMAL(10,2), sell DECIMAL(10,2),
            FOREIGN KEY(bill_id) REFERENCES bills(id),
            FOREIGN KEY(batch_id) REFERENCES batches(id))""")
        cur.execute("""CREATE TABLE IF NOT EXISTS app_users(
            user_id INT AUTO_INCREMENT PRIMARY KEY,
            username VARCHAR(64) NOT NULL UNIQUE,
            password_salt CHAR(32) NOT NULL,
            password_hash CHAR(64) NOT NULL,
            role ENUM('admin','employee') NOT NULL DEFAULT 'employee',
            is_active TINYINT(1) NOT NULL DEFAULT 1,
            created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP
        ) ENGINE=InnoDB""")
        cur.execute("""CREATE TABLE IF NOT EXISTS audit_logs(
            log_id BIGINT AUTO_INCREMENT PRIMARY KEY,
            user_id INT NULL,
            action VARCHAR(64) NOT NULL,
            details VARCHAR(1000) NOT NULL DEFAULT '',
            created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
            INDEX idx_audit_created(created_at),
            INDEX idx_audit_user(user_id)
        ) ENGINE=InnoDB""")
        # One-column loose-item migration. Preserve the previous two-column data,
        # translating it into regular / loose_qty / loose_weight before dropping measure_mode.
        cur.execute("SHOW COLUMNS FROM products LIKE 'item_mode'")
        if not cur.fetchone():
            cur.execute("ALTER TABLE products ADD COLUMN item_mode VARCHAR(16) NOT NULL DEFAULT 'regular'")
        cur.execute("SHOW COLUMNS FROM products LIKE 'measure_mode'")
        if cur.fetchone():
            cur.execute("UPDATE products SET item_mode=CASE WHEN item_mode='loose_weight' OR (item_mode='loose' AND LOWER(COALESCE(measure_mode,'')) IN ('weight','gram','grams','kg')) THEN 'loose_weight' WHEN item_mode='loose' THEN 'loose_qty' ELSE item_mode END")
            cur.execute("ALTER TABLE products DROP COLUMN measure_mode")
        else:
            cur.execute("UPDATE products SET item_mode=CASE WHEN item_mode='loose' THEN 'loose_qty' ELSE item_mode END")
        cur.execute("SHOW COLUMNS FROM batches LIKE 'name'")
        if cur.fetchone():
            _migrate(cur)
        # one flat view (product details + batch details) used by billing, stock and reports
        cur.execute(f"""CREATE OR REPLACE VIEW batch_view AS
            SELECT b.id, b.product_id AS pid, {PCODE} AS product_id,
                   COALESCE(p.barcode, {PCODE}) AS barcode, p.barcode AS barcode_raw, p.name, p.category, p.company,
                   p.weight, p.unit, p.item_mode, p.reorder, b.supplier, b.invoice_no, b.batch_code, b.serial_no,
                   b.qty, b.qty_left, b.buy, b.mrp, b.sell, b.expiry, b.remarks, b.created
            FROM batches b JOIN products p ON p.product_id = b.product_id""")


def _migrate(cur):
    """Older layout: every batch row repeated the product details. Splits it into products + batches."""
    for col in ("company VARCHAR(120)", "remarks VARCHAR(500)"):
        cur.execute("SHOW COLUMNS FROM batches LIKE %s", (col.split()[0],))
        if not cur.fetchone():
            cur.execute(f"ALTER TABLE batches ADD COLUMN {col} NULL")
    cur.execute("CREATE TABLE IF NOT EXISTS batches_backup AS SELECT * FROM batches")  # safety copy
    cur.execute("""INSERT INTO products(product_id, barcode, name, category, company, weight, unit, reorder, created)
                   SELECT CAST(SUBSTRING(b.product_id, 2) AS UNSIGNED), NULLIF(b.barcode, b.product_id), b.name,
                          b.category, b.company, b.weight, b.unit, b.reorder, b.created
                   FROM batches b JOIN (SELECT product_id, MAX(id) AS last_id FROM batches GROUP BY product_id) m
                        ON b.id = m.last_id""")
    cur.execute("ALTER TABLE batches ADD COLUMN pid INT NULL")
    cur.execute("UPDATE batches SET pid = CAST(SUBSTRING(product_id, 2) AS UNSIGNED)")
    cur.execute("""ALTER TABLE batches DROP COLUMN product_id, DROP COLUMN barcode, DROP COLUMN name,
                   DROP COLUMN category, DROP COLUMN company, DROP COLUMN weight, DROP COLUMN unit,
                   DROP COLUMN reorder""")
    cur.execute("""ALTER TABLE batches CHANGE pid product_id INT NOT NULL,
                   ADD FOREIGN KEY (product_id) REFERENCES products(product_id)""")


def query(sql, params=()):
    with session() as cur:
        cur.execute(sql, params)
        return cur.fetchall()


def execute(sql, params=()):
    with session() as cur:
        cur.execute(sql, params)


def add_stock(batch, product=None, product_id=None):
    """Saves a purchase batch. New item: pass `product`; existing item: pass `product_id`."""
    if int(batch.get("qty", 0)) <= 0 or int(batch.get("qty_left", 0)) < 0:
        raise ValueError("Stock quantities are invalid.")
    if any(float(batch.get(k, 0)) < 0 for k in ("buy", "mrp", "sell")):
        raise ValueError("Prices cannot be negative.")
    with session() as cur:
        if product_id is None:
            if product["barcode"]:
                cur.execute("SELECT product_id, name FROM products WHERE barcode=%s", (product["barcode"],))
                taken = cur.fetchone()
                if taken:
                    raise BarcodeTaken(code(taken["product_id"]), taken["name"])
            cur.execute("""INSERT INTO products(barcode, name, category, company, weight, unit, item_mode, reorder)
                           VALUES(%s,%s,%s,%s,%s,%s,%s,%s)""",
                        tuple(product[k] for k in ("barcode", "name", "category", "company", "weight",
                                                   "unit", "item_mode", "reorder")))
            product_id = cur.lastrowid
        batch = dict(batch, product_id=product_id)
        cur.execute(f"INSERT INTO batches({','.join(batch)}) VALUES({','.join(['%s'] * len(batch))})",
                    tuple(batch.values()))
    audit(None, "stock_batch_added", f"product_id={product_id}")
    return code(product_id)


def find_products(text):
    """Products whose name, barcode, Product ID or company STARTS with the text."""
    like = _prefix(text)
    return query(f"""SELECT p.*, {PCODE} AS code FROM products p
                     WHERE p.name LIKE %s OR p.barcode LIKE %s OR {PCODE} LIKE %s OR p.company LIKE %s
                     ORDER BY p.name LIMIT 15""", (like,) * 4)


def same_product(name, company):
    found = query(f"""SELECT p.*, {PCODE} AS code FROM products p
                      WHERE p.name=%s AND COALESCE(p.company,'')=%s LIMIT 1""", (name, company or ""))
    return found[0] if found else None


def add_many(items):
    """items = [(product, batch, product ID text or '')]. Adds all or nothing. Returns (rows, new products)."""
    new = 0
    with session() as cur:
        for product, batch, pid_text in items:
            pid = None
            if pid_text:
                cur.execute("SELECT product_id FROM products WHERE product_id=%s", (int(pid_text[1:]),))
            elif product["barcode"]:
                cur.execute("SELECT product_id FROM products WHERE barcode=%s", (product["barcode"],))
            else:
                cur.execute("SELECT product_id FROM products WHERE name=%s AND COALESCE(company,'')=%s LIMIT 1",
                            (product["name"], product["company"] or ""))
            found = cur.fetchone()
            if found:
                pid = found["product_id"]
            else:
                cur.execute("""INSERT INTO products(barcode, name, category, company, weight, unit, item_mode, reorder)
                               VALUES(%s,%s,%s,%s,%s,%s,%s,%s)""",
                            tuple(product[k] for k in ("barcode", "name", "category", "company", "weight",
                                                       "unit", "item_mode", "reorder")))
                pid = cur.lastrowid
                new += 1
            row = dict(batch, product_id=pid)
            cur.execute(f"INSERT INTO batches({','.join(row)}) VALUES({','.join(['%s'] * len(row))})",
                        tuple(row.values()))
    audit(None, "stock_csv_imported", f"rows={len(items)}; new_products={new}")
    return len(items), new


def find_product_exact(text):
    found = query(f"""SELECT p.*, {PCODE} AS code FROM products p
                      WHERE p.barcode=%s OR {PCODE}=%s LIMIT 1""", (text, text))
    return found[0] if found else None


def last_batch(product_id):
    found = query("SELECT * FROM batches WHERE product_id=%s ORDER BY id DESC LIMIT 1", (product_id,))
    return found[0] if found else None


def sellable(text):
    return query("""SELECT * FROM batch_view WHERE (barcode=%s OR product_id=%s) AND qty_left>0
                    AND (expiry IS NULL OR expiry>=CURDATE()) ORDER BY created,id""", (text, text))


def sellable_by_name(text):
    return query("""SELECT * FROM batch_view WHERE name LIKE %s AND qty_left>0
                    AND (expiry IS NULL OR expiry>=CURDATE()) ORDER BY created,id""", (_prefix(text),))


def stock(text=""):
    like = f"%{text}%"
    return query("""SELECT * FROM batch_view WHERE name LIKE %s OR barcode LIKE %s OR product_id LIKE %s
                    OR batch_code LIKE %s OR supplier LIKE %s OR company LIKE %s OR serial_no LIKE %s
                    ORDER BY created DESC""", (like,) * 7)


def stock_summary():
    return query("""SELECT pid, MAX(product_id) product_id, MAX(barcode) barcode, MAX(barcode_raw) barcode_raw,
                    MAX(name) name, MAX(category) category, MAX(company) company, MAX(weight) weight, MAX(unit) unit,
                    MAX(item_mode) item_mode, SUM(qty_left) left_qty,
                    MIN(reorder) reorder,
                    SUM(CASE WHEN item_mode='loose_weight' THEN qty_left*buy/100 ELSE qty_left*buy END) cost_value,
                    SUM(CASE WHEN item_mode='loose_weight' THEN qty_left*sell/100 ELSE qty_left*sell END) sell_value
                    FROM batch_view GROUP BY pid ORDER BY name""")


def suggest(text):
    """Batches whose name, seller, company, product ID, serial or barcode STARTS with the text."""
    like = _prefix(text)
    return query("""SELECT * FROM batch_view WHERE qty_left>0 AND (expiry IS NULL OR expiry>=CURDATE())
                    AND (name LIKE %s OR supplier LIKE %s OR company LIKE %s OR product_id LIKE %s
                         OR serial_no LIKE %s OR barcode LIKE %s)
                    ORDER BY name, created, id LIMIT 60""", (like,) * 6)


def checkout(lines, customer="", mode="Cash"):
    """lines = [(batch_row, qty)]. Returns the bill number. All or nothing."""
    if not lines or len(lines) > 500:
        raise ValueError("A bill must contain between 1 and 500 lines.")
    if len(customer) > 100 or mode not in ("Cash", "Card", "UPI"):
        raise ValueError("Customer or payment details are invalid.")
    for batch, qty in lines:
        if not isinstance(qty, int) or qty <= 0 or qty > 1_000_000:
            raise ValueError("Bill quantity must be a positive whole number.")
        if any(float(batch.get(k, 0)) < 0 for k in ("buy", "mrp", "sell")):
            raise ValueError("Bill contains an invalid price.")
    with session() as cur:
        factor = lambda b, q: (Decimal(q) / Decimal(100)) if b.get("item_mode") == "loose_weight" else Decimal(q)
        mrp = sum(((Decimal(str(b["sell"])) if b.get("item_mode") in ("loose_qty", "loose_weight") else Decimal(str(b["mrp"]))) * factor(b, q) for b, q in lines), Decimal(0))
        total = sum((Decimal(str(b["sell"])) * factor(b, q) for b, q in lines), Decimal(0))
        cur.execute("INSERT INTO bills(customer,pay_mode,mrp_total,total) VALUES(%s,%s,%s,%s)",
                    (customer, mode, mrp, total))
        bill = cur.lastrowid
        for b, q in lines:
            cur.execute("UPDATE batches SET qty_left=qty_left-%s WHERE id=%s AND qty_left>=%s",
                        (q, b["id"], q))
            if cur.rowcount != 1:
                raise LookupError(b["name"])
            cur.execute("""INSERT INTO sale_items(bill_id,batch_id,qty,buy,mrp,sell)
                           VALUES(%s,%s,%s,%s,%s,%s)""",
                        (bill, b["id"], q, b["buy"], b["mrp"], b["sell"]))
    audit(None, "bill_created", f"bill_id={bill}; lines={len(lines)}")
    return bill


def transactions():
    return query("""SELECT created, 'in' AS kind, batch_code AS ref, name, qty,
                    buy AS price, CASE WHEN item_mode='loose_weight' THEN qty*buy/100 ELSE qty*buy END AS amount,
                    NULL AS profit, item_mode FROM batch_view
                    UNION ALL
                    SELECT bills.created, 'out', CONCAT('#', bills.id), b.name, s.qty,
                    s.sell, CASE WHEN b.item_mode='loose_weight' THEN s.sell*s.qty/100 ELSE s.sell*s.qty END,
                    CASE WHEN b.item_mode='loose_weight' THEN (s.sell-s.buy)*s.qty/100 ELSE (s.sell-s.buy)*s.qty END,
                    b.item_mode
                    FROM sale_items s JOIN bills ON bills.id=s.bill_id
                    JOIN batch_view b ON b.id=s.batch_id
                    ORDER BY created DESC LIMIT 2000""")


def today():
    return query("""SELECT COUNT(DISTINCT bills.id) AS bills,
                    COALESCE(SUM(CASE WHEN p.item_mode='loose_weight' THEN s.sell*s.qty/100 ELSE s.sell*s.qty END),0) AS total,
                    COALESCE(SUM(CASE WHEN p.item_mode='loose_weight' THEN (s.sell-s.buy)*s.qty/100 ELSE (s.sell-s.buy)*s.qty END),0) AS profit
                    FROM sale_items s JOIN bills ON bills.id=s.bill_id
                    JOIN batch_view p ON p.id=s.batch_id
                    WHERE DATE(bills.created)=CURDATE()""")[0]


def get_bill(number):
    bill = query("SELECT * FROM bills WHERE id=%s", (number,))
    items = query("""SELECT b.name, b.weight, b.unit, b.item_mode, s.qty, s.mrp, s.sell FROM sale_items s
                     JOIN batch_view b ON b.id=s.batch_id WHERE s.bill_id=%s ORDER BY s.id""", (number,))
    return (bill[0] if bill else None), items


def last_bill_number():
    return query("SELECT MAX(id) AS n FROM bills")[0]["n"]


def audit(user_id, action, details=""):
    """Append a security/business event without ever recording credentials."""
    clean = str(details).replace("\x00", "")[:1000]
    if user_id is None:
        user_id = CURRENT_USER_ID
    with session() as cur:
        cur.execute("INSERT INTO audit_logs(user_id,action,details) VALUES(%s,%s,%s)",
                    (user_id, str(action)[:64], clean))
