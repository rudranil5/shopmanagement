"""All MySQL access for Shop Till."""
import configparser
import sys
from contextlib import contextmanager
from pathlib import Path

import pymysql
import pymysql.cursors

BASE = Path(sys.executable if getattr(sys, "frozen", False) else __file__).resolve().parent


def settings():
    cfg = configparser.ConfigParser(interpolation=None)
    if not cfg.read(BASE / "config.ini", encoding="utf-8"):
        raise RuntimeError("config.ini was not found next to the program.")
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


def init():
    try:
        _init()
    except pymysql.err.OperationalError as e:
        raise RuntimeError(f"{HINTS.get(e.args[0], '')}\n[{e.args[0]}] {e.args[1]}".strip())


def _init():
    name = settings()[1]
    if not name.isidentifier():
        raise RuntimeError("Database name may use only letters, numbers and _.")
    with session(use_db=False) as cur:
        cur.execute(f"CREATE DATABASE IF NOT EXISTS `{name}` CHARACTER SET utf8mb4")
    with session() as cur:
        cur.execute("""CREATE TABLE IF NOT EXISTS batches(
            id INT AUTO_INCREMENT PRIMARY KEY, product_id VARCHAR(20) NOT NULL,
            barcode VARCHAR(64) NOT NULL, name VARCHAR(150) NOT NULL, category VARCHAR(80),
            supplier VARCHAR(120), company VARCHAR(120), invoice_no VARCHAR(60), batch_code VARCHAR(40) NOT NULL,
            serial_no VARCHAR(80), weight DECIMAL(10,3) NULL, unit VARCHAR(10),
            qty INT NOT NULL, qty_left INT NOT NULL, buy DECIMAL(10,2) NOT NULL,
            mrp DECIMAL(10,2) NOT NULL, sell DECIMAL(10,2) NOT NULL, expiry DATE NULL,
            reorder INT NOT NULL DEFAULT 5, remarks VARCHAR(500), created DATETIME DEFAULT CURRENT_TIMESTAMP,
            INDEX(barcode), INDEX(product_id))""")
        cur.execute("""CREATE TABLE IF NOT EXISTS bills(
            id INT AUTO_INCREMENT PRIMARY KEY, created DATETIME DEFAULT CURRENT_TIMESTAMP,
            customer VARCHAR(100), pay_mode VARCHAR(20),
            mrp_total DECIMAL(12,2) NOT NULL, total DECIMAL(12,2) NOT NULL)""")
        cur.execute("""CREATE TABLE IF NOT EXISTS sale_items(
            id INT AUTO_INCREMENT PRIMARY KEY, bill_id INT NOT NULL, batch_id INT NOT NULL,
            qty INT NOT NULL, buy DECIMAL(10,2), mrp DECIMAL(10,2), sell DECIMAL(10,2),
            FOREIGN KEY(bill_id) REFERENCES bills(id),
            FOREIGN KEY(batch_id) REFERENCES batches(id))""")
        for col in ("company VARCHAR(120)", "remarks VARCHAR(500)"):  # databases made by an older version
            cur.execute("SHOW COLUMNS FROM batches LIKE %s", (col.split()[0],))
            if not cur.fetchone():
                cur.execute(f"ALTER TABLE batches ADD COLUMN {col} NULL")


def query(sql, params=()):
    with session() as cur:
        cur.execute(sql, params)
        return cur.fetchall()


def execute(sql, params=()):
    with session() as cur:
        cur.execute(sql, params)


def add_batch(d):
    """Saves one purchase batch. Returns its product ID, created if the product is new."""
    with session() as cur:
        if d["barcode"]:
            cur.execute("SELECT product_id FROM batches WHERE barcode=%s LIMIT 1", (d["barcode"],))
        else:  # manual entry: the same typed name reuses its generated product ID
            cur.execute("SELECT product_id FROM batches WHERE name=%s AND barcode=product_id LIMIT 1",
                        (d["name"],))
        found = cur.fetchone()
        if found:
            pid = found["product_id"]
        else:
            cur.execute("SELECT COALESCE(MAX(CAST(SUBSTRING(product_id,2) AS UNSIGNED)),0)+1 AS n FROM batches")
            pid = f"P{int(cur.fetchone()['n']):05d}"
        d = dict(d, product_id=pid, barcode=d["barcode"] or pid)
        cur.execute(f"INSERT INTO batches({','.join(d)}) VALUES({','.join(['%s'] * len(d))})",
                    tuple(d.values()))
    return pid


def sellable(code):
    return query("""SELECT * FROM batches WHERE (barcode=%s OR product_id=%s) AND qty_left>0
                    AND (expiry IS NULL OR expiry>=CURDATE()) ORDER BY created,id""", (code, code))


def sellable_by_name(text):
    return query("""SELECT * FROM batches WHERE name LIKE %s AND qty_left>0
                    AND (expiry IS NULL OR expiry>=CURDATE()) ORDER BY created,id""", (f"{text}%",))


def stock(text=""):
    like = f"%{text}%"
    return query("""SELECT * FROM batches WHERE name LIKE %s OR barcode LIKE %s OR product_id LIKE %s
                    OR batch_code LIKE %s OR supplier LIKE %s OR company LIKE %s OR serial_no LIKE %s
                    ORDER BY created DESC""", (like,) * 7)


def stock_summary():
    return query("""SELECT product_id, MAX(barcode) barcode, MAX(name) name, MAX(category) category,
                    MAX(weight) weight, MAX(unit) unit, SUM(qty_left) left_qty, MIN(reorder) reorder,
                    SUM(qty_left*buy) cost_value, SUM(qty_left*sell) sell_value
                    FROM batches GROUP BY product_id ORDER BY name""")


def checkout(lines, customer="", mode="Cash"):
    """lines = [(batch_row, qty)]. Returns the bill number. All or nothing."""
    with session() as cur:
        mrp = sum(b["mrp"] * q for b, q in lines)
        total = sum(b["sell"] * q for b, q in lines)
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
    return bill


def transactions():
    return query("""SELECT created, 'in' AS kind, batch_code AS ref, name, qty,
                    buy AS price, qty*buy AS amount, NULL AS profit FROM batches
                    UNION ALL
                    SELECT bills.created, 'out', CONCAT('#', bills.id), b.name, s.qty,
                    s.sell, s.sell*s.qty, (s.sell-s.buy)*s.qty
                    FROM sale_items s JOIN bills ON bills.id=s.bill_id
                    JOIN batches b ON b.id=s.batch_id
                    ORDER BY created DESC LIMIT 2000""")


def today():
    return query("""SELECT COUNT(DISTINCT bills.id) AS bills,
                    COALESCE(SUM(s.sell*s.qty),0) AS total,
                    COALESCE(SUM((s.sell-s.buy)*s.qty),0) AS profit
                    FROM sale_items s JOIN bills ON bills.id=s.bill_id
                    WHERE DATE(bills.created)=CURDATE()""")[0]


def suggest(text):
    """Batches whose name, seller, company, product ID, serial or barcode STARTS with the text."""
    like = text.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%"
    return query("""SELECT * FROM batches WHERE qty_left>0 AND (expiry IS NULL OR expiry>=CURDATE())
                    AND (name LIKE %s OR supplier LIKE %s OR company LIKE %s OR product_id LIKE %s
                         OR serial_no LIKE %s OR barcode LIKE %s)
                    ORDER BY name, created, id LIMIT 15""", (like,) * 6)


def get_bill(number):
    bill = query("SELECT * FROM bills WHERE id=%s", (number,))
    items = query("""SELECT b.name, b.weight, b.unit, s.qty, s.mrp, s.sell FROM sale_items s
                     JOIN batches b ON b.id=s.batch_id WHERE s.bill_id=%s ORDER BY s.id""", (number,))
    return (bill[0] if bill else None), items


def last_bill_number():
    return query("SELECT MAX(id) AS n FROM bills")[0]["n"]
