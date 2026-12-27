"""Shop Till (Qt): stock and billing, English and Bengali. Run: python app.py"""
import configparser
import csv
import functools
import html
import sys
from datetime import date, datetime
from decimal import Decimal, InvalidOperation
from pathlib import Path

from PySide6.QtCore import Qt, QStringListModel, QTimer
from PySide6.QtGui import (QColor, QFont, QFontDatabase, QKeySequence, QPalette, QShortcut,
                           QTextDocument)
from PySide6.QtPrintSupport import QPrintPreviewDialog, QPrinter
from PySide6.QtWidgets import (QAbstractItemView, QApplication, QComboBox, QCompleter, QFileDialog, QFrame,
                               QGridLayout, QHBoxLayout, QHeaderView, QInputDialog, QLabel,
                               QLineEdit, QMainWindow, QMessageBox, QPushButton, QStackedWidget,
                               QTableWidget, QTableWidgetItem, QVBoxLayout, QWidget)

import db
import strings
from strings import t

GREEN, GOLD = "#0f5c43", "#f2b01e"
ZOOM = 1.3  # screen size of everything: 1.0 = small, 1.3 = default, 1.5 = large, 1.8 = very large
STATE = {"low": "#ffe3b0", "out": "#ffc9c4"}
KEYS = ["billing", "stockin", "stock", "batches", "trans"]
FIELDS = ["barcode", "name", "category", "company", "supplier", "invoice_no", "batch_code", "serial_no",
          "weight", "unit", "qty", "buy", "mrp", "sell", "expiry", "reorder", "remarks"]
QSS = f"""
QMainWindow, QStackedWidget > QWidget {{ background:#f4f7f5; }}
QFrame#side {{ background:{GREEN}; }}
QPushButton {{ background:{GREEN}; color:white; border:0; border-radius:6px; padding:9px 14px; font-weight:600; }}
QPushButton:hover {{ background:#0a4432; }}
QPushButton#nav {{ background:transparent; text-align:left; padding:12px 14px; }}
QPushButton#nav:hover {{ background:#0a4432; }}
QPushButton#nav:checked, QPushButton#gold {{ background:{GOLD}; color:black; }}
QLineEdit, QComboBox {{ padding:7px; border:1px solid #b9c9c1; border-radius:6px; background:white; }}
QTableWidget {{ background:white; alternate-background-color:#eef4f1; gridline-color:#dde7e2;
               selection-background-color:{GREEN}; selection-color:white; }}
QHeaderView::section {{ background:#dcebe4; padding:6px; border:0; font-weight:600; }}
"""


def money(v):
    return f"₹{v:,.2f}"


def num(text, places="0.01", empty_ok=False):
    text = text.strip()
    if empty_ok and not text:
        return None
    try:
        v = Decimal(text)
        if not v.is_finite() or v < 0:
            raise InvalidOperation
    except InvalidOperation:
        raise ValueError(t("e_num", text))
    return v.quantize(Decimal(places))


def plain(d):
    return format(d.normalize(), "f")  # 100.000 shows as 100


def when(dt):
    return f"{dt:%d-%m-%Y %H:%M}"


def wt(row):
    return f"{plain(row['weight'])} {row['unit']}" if row["weight"] is not None else ""


def safe(fn):
    @functools.wraps(fn)
    def run(self, *_):
        try:
            fn(self)
        except Exception as e:
            QMessageBox.critical(self, "Shop Till", str(e))
    return run


def make_table(heads):
    tb = QTableWidget(0, len(heads))
    tb.setHorizontalHeaderLabels(heads)
    tb.setEditTriggers(QAbstractItemView.NoEditTriggers)
    tb.setSelectionBehavior(QAbstractItemView.SelectRows)
    tb.setSelectionMode(QAbstractItemView.SingleSelection)
    tb.setAlternatingRowColors(True)
    tb.verticalHeader().setVisible(False)
    tb.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeToContents)
    tb.horizontalHeader().setStretchLastSection(True)
    return tb


def fill(tb, rows, right=()):
    tb.setRowCount(len(rows))
    for r, (rid, values, *state) in enumerate(rows):
        for c, v in enumerate(values):
            item = QTableWidgetItem(str(v))
            if c in right:
                item.setTextAlignment(Qt.AlignRight | Qt.AlignVCenter)
            if c == 0:
                item.setData(Qt.UserRole, rid)
            if state and state[0] in STATE:
                item.setBackground(QColor(STATE[state[0]]))
            tb.setItem(r, c, item)


def picked(tb):
    rows = tb.selectionModel().selectedRows()
    return tb.item(rows[0].row(), 0).data(Qt.UserRole) if rows else None


def button(text, slot, name=""):
    b = QPushButton(text)
    b.clicked.connect(slot)
    if name:
        b.setObjectName(name)
    return b


def shop_info():
    """Shop name, address and phone for the printed bill (the [shop] part of config.ini)."""
    cfg = configparser.ConfigParser(interpolation=None)
    cfg.read(db.BASE / "config.ini", encoding="utf-8")
    s = cfg["shop"] if cfg.has_section("shop") else {}
    return s.get("name", "Shop Till"), s.get("address", ""), s.get("phone", "")


def search_box():
    s = QLineEdit()
    s.setPlaceholderText(t("search"))
    return s


class App(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("Shop Till")
        self.bill = {}  # lines of the bill being made: batch id -> [copy of batch row, qty]
        self.forced = set()  # lines the seller agreed to sell below the warning level
        for n in range(len(KEYS)):
            QShortcut(QKeySequence(f"F{n + 1}"), self, activated=lambda i=n: self.show_page(i))
        QShortcut(QKeySequence("F9"), self, activated=self.complete_sale)
        self.build_ui(0)

    # ---------- frame and navigation ----------
    def build_ui(self, start):
        root = QWidget()
        self.setCentralWidget(root)
        lay = QHBoxLayout(root)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(0)
        side = QFrame()
        side.setObjectName("side")
        side.setFixedWidth(int(210 * ZOOM))
        sl = QVBoxLayout(side)
        title = QLabel("Shop Till")
        title.setStyleSheet("color:white; font-size:20pt; font-weight:700; padding:12px 6px;")
        sl.addWidget(title)
        self.nav = []
        for n, key in enumerate(KEYS):
            b = button(f"{t(key)}   F{n + 1}", lambda _=False, i=n: self.show_page(i), "nav")
            b.setCheckable(True)
            self.nav.append(b)
            sl.addWidget(b)
        sl.addStretch()
        sl.addWidget(button("বাংলা  (Bengali)" if strings.LANG == 0 else "English",
                            lambda: QTimer.singleShot(0, self.toggle_lang), "gold"))
        self.stack = QStackedWidget()
        for key, build in zip(KEYS, (self.build_billing, self.build_stock_in, self.build_stock,
                                     self.build_batches, self.build_trans)):
            page = QWidget()
            self.v = QVBoxLayout(page)
            self.v.setContentsMargins(20, 14, 20, 14)
            head = QLabel(t(key))
            head.setStyleSheet("font-size:20pt; font-weight:700;")
            self.v.addWidget(head)
            build()
            self.stack.addWidget(page)
        lay.addWidget(side)
        lay.addWidget(self.stack, 1)
        self.show_page(start)

    def toggle_lang(self):
        strings.toggle()
        self.build_ui(self.cur)

    def show_page(self, i):
        self.cur = i
        self.stack.setCurrentIndex(i)
        for k, b in enumerate(self.nav):
            b.setChecked(k == i)
        try:
            (self.scan.setFocus, self.fields["barcode"].setFocus, self.load_stock,
             self.load_batches, self.load_trans)[i]()
        except Exception as e:
            QMessageBox.critical(self, "Shop Till", str(e))

    # ---------- Billing ----------
    def build_billing(self):
        v = self.v
        top = QHBoxLayout()
        self.scan = QLineEdit()
        self.scan.setPlaceholderText(t("scan"))
        self.scan.setStyleSheet("font-size:16pt; padding:10px;")
        self.scan.returnPressed.connect(self.add_item)
        self.qty_box = QLineEdit()
        self.qty_box.setPlaceholderText(t("qty"))
        self.qty_box.setStyleSheet("font-size:16pt; padding:10px;")
        self.qty_box.setFixedWidth(int(90 * ZOOM))
        self.sugg = QStringListModel()
        self.sugg_rows = {}
        self.completer = QCompleter(self.sugg, self.scan)
        self.completer.setFilterMode(Qt.MatchContains)
        self.completer.setCaseSensitivity(Qt.CaseInsensitive)
        self.completer.setCompletionMode(QCompleter.UnfilteredPopupCompletion)
        self.completer.setMaxVisibleItems(8)
        self.completer.activated[str].connect(self.pick_suggestion)
        self.scan.setCompleter(self.completer)
        self.sugg_timer = QTimer(self)
        self.sugg_timer.setSingleShot(True)
        self.sugg_timer.setInterval(150)
        self.sugg_timer.timeout.connect(self.refresh_suggestions)
        self.scan.textChanged.connect(lambda _text: self.sugg_timer.start())
        top.addWidget(self.scan, 1)
        top.addWidget(self.qty_box)
        v.addLayout(top)
        row = QHBoxLayout()
        self.customer = QLineEdit()
        self.customer.setPlaceholderText(t("customer"))
        self.customer.setFixedWidth(int(260 * ZOOM))
        self.pay = QComboBox()
        self.pay.addItems([t(m) for m in ("Cash", "Card", "UPI")])
        row.addWidget(self.customer)
        row.addWidget(self.pay)
        row.addStretch()
        v.addLayout(row)
        self.bill_table = make_table([t(k) for k in ("item", "batch", "qty", "mrp", "price", "amount", "stock_left")])
        self.bill_table.setEditTriggers(QAbstractItemView.EditKeyPressed)
        self.bill_table.cellClicked.connect(self.start_edit)  # one tap edits quantity or price
        self.bill_table.itemChanged.connect(self.cell_edited)
        self.bill_table.horizontalHeader().setStretchLastSection(False)
        self.bill_table.horizontalHeader().setSectionResizeMode(0, QHeaderView.Stretch)
        v.addWidget(self.bill_table, 1)
        hint = QLabel(t("hint_qty"))
        hint.setStyleSheet("color:#5b6e66;")
        v.addWidget(hint)
        self.warn = QLabel()
        self.warn.setStyleSheet("color:#c0261d; font-weight:700;")
        v.addWidget(self.warn)
        foot = QHBoxLayout()
        self.saving = QLabel()
        self.saving.setStyleSheet("font-size:12pt;")
        self.saving.setMinimumWidth(int(260 * ZOOM))
        self.payable = QLabel()
        self.payable.setStyleSheet("font-size:28pt; font-weight:700;")
        self.payable.setMinimumWidth(int(210 * ZOOM))
        self.payable.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        foot.addWidget(self.saving)
        foot.addStretch()
        foot.addWidget(self.payable)
        foot.addWidget(button(t("remove"), self.remove_one))
        foot.addWidget(button(t("clear"), self.clear_bill))
        foot.addWidget(button(t("print_last"), self.print_last))
        foot.addWidget(button(t("complete"), self.complete_sale, "gold"))
        v.addLayout(foot)
        self.draw_bill()

    def read_count(self):
        count = self.qty_box.text().strip() or "1"
        self.qty_box.clear()
        if not count.isdecimal() or int(count) < 1:
            raise ValueError(t("e_qty"))
        return int(count)

    @safe
    def add_item(self):
        code = self.scan.text().strip()
        self.scan.clear()
        if not code:
            return
        count = self.read_count()
        rows = db.sellable(code)
        if not rows:  # not a barcode or ID: try the start of a name
            rows = db.sellable_by_name(code)
            found = {r["product_id"]: r["name"] for r in rows}
            if len(found) > 1:
                raise ValueError(t("e_many", "\n".join(f"{p}  {n}" for p, n in list(found.items())[:8])))
        self.put(rows, count, code)

    def put(self, rows, count, label):
        """Adds `count` pieces from `rows` (oldest batch first) to the bill."""
        have = lambda b: self.bill[b["id"]][1] if b["id"] in self.bill else 0
        if not rows or sum(b["qty_left"] - have(b) for b in rows) < count:
            raise ValueError(t("e_nostock", label))
        plan = []
        for b in rows:
            take = min(count, b["qty_left"] - have(b))
            if take > 0:
                plan.append((b, take))
                count -= take
        agreed = set()
        for b, take in plan:  # below the warning level: ask before adding anything
            left = b["qty_left"] - have(b) - take
            if left < b["reorder"] and b["id"] not in self.forced:
                if not self.confirm_low(b["name"], left, b["reorder"]):
                    return
                agreed.add(b["id"])
        self.forced |= agreed
        for b, take in plan:
            self.bill.setdefault(b["id"], [dict(b), 0])[1] += take
        self.draw_bill()

    def ask(self, title, text):
        box = QMessageBox(QMessageBox.Warning, title, text, parent=self)
        yes = box.addButton(t("yes"), QMessageBox.YesRole)
        no = box.addButton(t("no"), QMessageBox.NoRole)
        box.setDefaultButton(no)
        box.exec()
        return box.clickedButton() is yes

    def confirm_low(self, name, left, level):
        return self.ask(t("warn_t"), t("warn_low", name, left, level))

    def refresh_suggestions(self):
        text = self.scan.text().strip()
        if not text or " · " in text:  # empty, or the popup is previewing a choice
            return
        try:
            rows = db.suggest(text)
        except Exception:
            return
        self.sugg_rows = {}
        for r in rows:
            parts = [r["product_id"], r["name"], r["company"], r["supplier"], r["batch_code"],
                     f"S/N {r['serial_no']}" if r["serial_no"] else "", money(r["sell"]),
                     f"{t('left')} {r['qty_left']}"]
            self.sugg_rows[" · ".join(p for p in parts if p)] = r
        self.sugg.setStringList(list(self.sugg_rows))
        if rows and self.scan.hasFocus():
            self.completer.complete()

    def pick_suggestion(self, text):
        try:
            row = self.sugg_rows.get(text)
            self.scan.clear()
            if row is None:
                self.scan.setText(text.split(" · ")[0])
                return self.add_item()
            self.put([row], self.read_count(), row["name"])
        except Exception as e:
            QMessageBox.critical(self, "Shop Till", str(e))

    def cell_edited(self, item):
        if item.column() not in (2, 4):
            return
        try:
            bid = self.bill_table.item(item.row(), 0).data(Qt.UserRole)
            line = self.bill[bid]
            batch = line[0]
            text = item.text().replace("₹", "").replace(",", "").strip()
            if item.column() == 2:  # quantity
                if not text.isdecimal():
                    raise ValueError(t("e_qty"))
                n = int(text)
                if n > batch["qty_left"]:
                    raise ValueError(t("e_notenough", batch["name"]))
                left = batch["qty_left"] - n
                if n > line[1] and left < batch["reorder"] and bid not in self.forced:
                    if self.confirm_low(batch["name"], left, batch["reorder"]):
                        self.forced.add(bid)
                    else:
                        n = line[1]
                if n:
                    line[1] = n
                else:
                    del self.bill[bid]
            else:  # selling price, for this bill only
                price = num(text)
                if price > batch["mrp"]:
                    raise ValueError(t("e_mrp"))
                batch["sell"] = price
        except Exception as e:
            QTimer.singleShot(0, lambda m=str(e): QMessageBox.critical(self, "Shop Till", m))
        QTimer.singleShot(0, self.redraw_bill)

    def start_edit(self, row, col):
        if col in (2, 4):
            self.bill_table.editItem(self.bill_table.item(row, col))

    def redraw_bill(self):
        self.draw_bill()
        self.scan.setFocus()

    @safe
    def remove_one(self):
        bid = picked(self.bill_table)
        if bid in self.bill:
            self.bill[bid][1] -= 1
            if self.bill[bid][1] == 0:
                del self.bill[bid]
        self.draw_bill()

    @safe
    def clear_bill(self):
        self.bill.clear()
        self.forced.clear()
        self.draw_bill()

    def draw_bill(self):
        self.bill_table.blockSignals(True)
        fill(self.bill_table, [(i, (b["name"], b["batch_code"], q, money(b["mrp"]), money(b["sell"]),
                                    money(b["sell"] * q), b["qty_left"] - q)) for i, (b, q) in self.bill.items()],
             right=(2, 3, 4, 5, 6))
        low = []
        for r, (b, q) in enumerate(self.bill.values()):
            for c in (0, 1, 3, 5, 6):  # only quantity and price can be edited
                cell = self.bill_table.item(r, c)
                cell.setFlags(cell.flags() & ~Qt.ItemIsEditable)
            if b["qty_left"] - q < b["reorder"]:  # warning level: shown in red
                cell = self.bill_table.item(r, 6)
                cell.setForeground(QColor("#c0261d"))
                cell.setBackground(QColor(STATE["out"]))
                low.append(f"{b['name']} ({b['qty_left'] - q})")
        self.bill_table.blockSignals(False)
        self.warn.setText(t("warn_line", ", ".join(low)) if low else "")
        mrp = sum((b["mrp"] * q for b, q in self.bill.values()), Decimal(0))
        total = sum((b["sell"] * q for b, q in self.bill.values()), Decimal(0))
        pct = (mrp - total) / mrp * 100 if mrp else 0
        self.saving.setText(f"{t('mrp_total')}: {money(mrp)}\n{t('discount')}: {money(mrp - total)} ({pct:.1f}%)")
        self.payable.setText(money(total))

    @safe
    def complete_sale(self):
        if self.cur != 0 or not self.bill:
            return
        lines = [tuple(v) for v in self.bill.values()]
        mode = ("Cash", "Card", "UPI")[self.pay.currentIndex()]
        customer = self.customer.text().strip()
        try:
            number = db.checkout(lines, customer, mode)
        except LookupError as e:
            raise ValueError(t("e_notenough", e.args[0]))
        self.bill.clear()
        self.forced.clear()
        self.customer.clear()
        self.draw_bill()
        box = QMessageBox(QMessageBox.Question, t("sale_t"), t("sale_ok", number), parent=self)
        yes = box.addButton(t("yes"), QMessageBox.YesRole)
        box.addButton(t("no"), QMessageBox.NoRole)
        box.exec()
        if box.clickedButton() is yes:
            self.print_bill(number)
        self.scan.setFocus()

    def receipt_html(self, bill, items):
        name, address, phone = shop_info()
        esc = html.escape
        rows = ""
        for n, i in enumerate(items, 1):
            size = f" {plain(i['weight'])}{i['unit']}" if i["weight"] is not None else ""
            rows += (f"<tr><td>{n}</td><td>{esc(i['name'] + size)}</td><td align='center'>{i['qty']}</td>"
                     f"<td align='right'>{money(i['mrp'])}</td><td align='right'>{money(i['sell'])}</td>"
                     f"<td align='right'>{money(i['sell'] * i['qty'])}</td></tr>")
        heads = "".join(f"<th align='{al}'>{t(k) if k else '#'}</th>" for k, al in (
            ("", "left"), ("item", "left"), ("qty", "center"), ("mrp", "right"), ("price", "right"), ("amount", "right")))
        mrp, total = bill["mrp_total"], bill["total"]
        saved = mrp - total
        pct = saved / mrp * 100 if mrp else 0
        who = f"{t('r_cust')}: {esc(bill['customer'])}" if bill["customer"] else ""
        mode = t(bill["pay_mode"]) if bill["pay_mode"] in ("Cash", "Card", "UPI") else ""
        return f"""
<h2 align='center' style='margin:0'>{esc(name)}</h2>
<p align='center' style='margin:0'>{esc(address)}<br>{esc(phone)}</p><hr>
<table width='100%'><tr><td>{t('r_no')} <b>{bill['id']}</b></td><td align='right'>{when(bill['created'])}</td></tr>
<tr><td>{who}</td><td align='right'>{t('r_pay')}: {mode}</td></tr></table><hr>
<table width='100%' cellspacing='0' cellpadding='3'><tr bgcolor='#e6e6e6'>{heads}</tr>{rows}</table><hr>
<table width='100%' cellpadding='2'>
<tr><td align='right'>{t('mrp_total')}</td><td align='right' width='28%'>{money(mrp)}</td></tr>
<tr><td align='right'>{t('discount')} ({pct:.1f}%)</td><td align='right'>- {money(saved)}</td></tr>
<tr><td align='right'><b>{t('r_total')}</b></td><td align='right'><b style='font-size:13pt'>{money(total)}</b></td></tr>
</table><hr><p align='center'>{t('r_saved')} {money(saved)}<br>{t('r_thanks')}</p>"""

    def print_bill(self, number):
        bill, items = db.get_bill(number)
        if not bill:
            raise ValueError(t("no_bill"))
        doc = QTextDocument()
        font = QFont()
        font.setPointSize(9)
        doc.setDefaultFont(font)
        doc.setHtml(self.receipt_html(bill, items))
        printer = QPrinter(QPrinter.HighResolution)
        preview = QPrintPreviewDialog(printer, self)  # has a Print button and a printer chooser
        preview.paintRequested.connect(doc.print_)
        preview.resize(900, 700)
        preview.exec()

    @safe
    def print_last(self):
        number = db.last_bill_number()
        if not number:
            raise ValueError(t("no_bill"))
        self.print_bill(number)

    # ---------- Stock in ----------
    def build_stock_in(self):
        self.v.addWidget(QLabel(t("autonote")))
        grid = QGridLayout()
        self.fields = {}
        for n, key in enumerate(FIELDS):
            r, c = divmod(n, 3)
            span = 1
            if key == "remarks":  # one wide box on its own row
                r, c, span = (len(FIELDS) + 1) // 3, 0, 3
            grid.addWidget(QLabel(t("f_" + key)), r * 2, c)
            if key == "unit":
                w = QComboBox()
                w.addItems(["g", "kg", "ml", "L", "pcs"])
            else:
                w = QLineEdit()
            grid.addWidget(w, r * 2 + 1, c, 1, span)
            self.fields[key] = w
        self.fields["barcode"].returnPressed.connect(self.prefill)
        self.v.addLayout(grid)
        self.v.addWidget(button(t("save"), self.save_stock, "gold"), alignment=Qt.AlignRight)
        self.v.addStretch()

    def set_field(self, key, value):
        w = self.fields[key]
        if key == "unit":
            w.setCurrentText(value or "g")
        else:
            w.setText("" if value is None else plain(value) if isinstance(value, Decimal) else str(value))

    @safe
    def prefill(self):
        code = self.fields["barcode"].text().strip()
        found = db.query("SELECT * FROM batches WHERE barcode=%s OR product_id=%s ORDER BY id DESC LIMIT 1",
                         (code, code))
        if found:
            for k in ("name", "category", "company", "supplier", "weight", "unit", "reorder", "buy", "mrp", "sell"):
                self.set_field(k, found[0][k])
            self.fields["qty"].setFocus()
        else:
            self.fields["name"].setFocus()

    @safe
    def save_stock(self):
        d = {k: (w.currentText() if k == "unit" else w.text().strip()) for k, w in self.fields.items()}
        if not d["name"]:
            raise ValueError(t("e_name"))
        if not d["qty"].isdecimal() or int(d["qty"]) < 1:
            raise ValueError(t("e_qty"))
        if d["reorder"] and not d["reorder"].isdecimal():
            raise ValueError(t("e_num", d["reorder"]))
        d["qty"] = d["qty_left"] = int(d["qty"])
        d["reorder"] = int(d["reorder"] or 5)
        d["weight"] = num(d["weight"], "0.001", True)
        for k in ("buy", "mrp", "sell"):
            d[k] = num(d[k])
        if d["sell"] > d["mrp"]:
            raise ValueError(t("e_mrp"))
        try:
            d["expiry"] = date.fromisoformat(d["expiry"]) if d["expiry"] else None
        except ValueError:
            raise ValueError(t("e_date"))
        d["batch_code"] = d["batch_code"] or f"B{datetime.now():%y%m%d%H%M%S}"
        pid = db.add_batch(d)
        for k in FIELDS:
            self.set_field(k, "")
        self.fields["barcode"].setFocus()
        QMessageBox.information(self, t("saved"), t("added", d["qty"], d["name"], pid))

    # ---------- Current stock ----------
    def build_stock(self):
        self.sum_label = QLabel()
        self.sum_label.setStyleSheet("font-weight:700;")
        self.s_search = search_box()
        self.s_search.textChanged.connect(self.load_stock)
        self.stock_table = make_table([t(k) for k in ("pid", "item", "category", "weight", "instock",
                                                      "costval", "sellval", "status")])
        for w in (self.sum_label, self.s_search):
            self.v.addWidget(w)
        self.v.addWidget(self.stock_table, 1)

    @safe
    def load_stock(self):
        q = self.s_search.text().strip().lower()
        rows, cost, flagged = [], Decimal(0), 0
        for r in db.stock_summary():
            if q not in f"{r['name']} {r['product_id']} {r['barcode']} {r['category'] or ''}".lower():
                continue
            left = int(r["left_qty"])
            state = "out" if left == 0 else "low" if left < r["reorder"] else "ok"
            flagged += state != "ok"
            cost += r["cost_value"]
            rows.append((r["product_id"], (r["product_id"], r["name"], r["category"] or "", wt(r), left,
                                           money(r["cost_value"]), money(r["sell_value"]), t(state)), state))
        fill(self.stock_table, rows)
        self.sum_label.setText(t("sum_stock", len(rows), money(cost), flagged))

    # ---------- Batches ----------
    def build_batches(self):
        self.b_search = search_box()
        self.b_search.textChanged.connect(self.load_batches)
        self.batch_table = make_table([t(k) for k in (
            "pid", "item", "company", "batch", "serial", "bought_on", "seller", "invoice", "expiry",
            "bought", "left", "buy", "mrp", "price", "remarks")])
        self.batch_table.itemDoubleClicked.connect(self.set_price)
        self.v.addWidget(self.b_search)
        self.v.addWidget(self.batch_table, 1)
        self.v.addWidget(button(t("setprice"), self.set_price, "gold"), alignment=Qt.AlignRight)

    @safe
    def load_batches(self):
        self.batch_rows = {r["id"]: r for r in db.stock(self.b_search.text().strip())}
        fill(self.batch_table, [(i, (r["product_id"], r["name"], r["company"] or "", r["batch_code"],
                                     r["serial_no"] or "", when(r["created"]), r["supplier"] or "",
                                     r["invoice_no"] or "", r["expiry"] or "", r["qty"], r["qty_left"],
                                     money(r["buy"]), money(r["mrp"]), money(r["sell"]), r["remarks"] or ""),
                                 "out" if r["qty_left"] == 0 else "low" if r["qty_left"] < r["reorder"] else "")
                                for i, r in self.batch_rows.items()])

    @safe
    def set_price(self):
        bid = picked(self.batch_table)
        if bid is None:
            return
        row = self.batch_rows[bid]
        text, ok = QInputDialog.getText(self, t("setprice"), t("askprice", row["name"], money(row["mrp"])))
        if not ok:
            return
        price = num(text)
        if price > row["mrp"]:
            raise ValueError(t("e_mrp"))
        db.execute("UPDATE batches SET sell=%s WHERE id=%s", (price, bid))
        if bid in self.bill:
            self.bill[bid][0]["sell"] = price
            self.draw_bill()
        self.load_batches()

    # ---------- Transactions ----------
    def build_trans(self):
        self.t_summary = QLabel()
        self.t_summary.setStyleSheet("font-weight:700;")
        self.filter = QComboBox()
        self.filter.addItems([t("all"), t("fbought"), t("fsold")])
        self.filter.currentIndexChanged.connect(self.load_trans)
        self.trans_table = make_table([t(k) for k in ("datetime", "type", "ref", "item", "qty", "price",
                                                      "amount", "profit")])
        self.trans_rows = []
        top = QHBoxLayout()
        top.addWidget(self.filter)
        top.addStretch()
        top.addWidget(button(t("print"), self.print_selected))
        top.addWidget(button(t("export"), self.export))
        self.v.addWidget(self.t_summary)
        self.v.addLayout(top)
        self.v.addWidget(self.trans_table, 1)

    @safe
    def load_trans(self):
        d = db.today()
        self.t_summary.setText(t("today", d["bills"], money(d["total"]), money(d["profit"])))
        want = (None, "in", "out")[self.filter.currentIndex()]
        self.trans_rows = [r for r in db.transactions() if want in (None, r["kind"])]
        fill(self.trans_table, [(n, (when(r["created"]), t("in" if r["kind"] == "in" else "out_t"), r["ref"],
                                     r["name"], r["qty"], money(r["price"]), money(r["amount"]),
                                     "" if r["profit"] is None else money(r["profit"])))
                                for n, r in enumerate(self.trans_rows)])

    @safe
    def print_selected(self):
        n = picked(self.trans_table)
        if n is None or self.trans_rows[n]["kind"] != "out":
            raise ValueError(t("e_nobill"))
        self.print_bill(int(self.trans_rows[n]["ref"].lstrip("#")))

    @safe
    def export(self):
        path, _ = QFileDialog.getSaveFileName(self, t("export"), "transactions.csv", "CSV (*.csv)")
        if self.trans_rows and path:
            with open(path, "w", newline="", encoding="utf-8-sig") as f:
                out = csv.DictWriter(f, fieldnames=self.trans_rows[0].keys())
                out.writeheader()
                out.writerows(self.trans_rows)


def main():
    app = QApplication(sys.argv)
    app.setStyle("Fusion")  # same look everywhere, whatever the system theme
    palette = QPalette()
    for role, color in ((QPalette.Window, "#f4f7f5"), (QPalette.WindowText, "#10261e"),
                        (QPalette.Base, "#ffffff"), (QPalette.AlternateBase, "#eef4f1"),
                        (QPalette.Text, "#10261e"), (QPalette.Button, "#ffffff"),
                        (QPalette.ButtonText, "#10261e"), (QPalette.Highlight, GREEN),
                        (QPalette.HighlightedText, "#ffffff"), (QPalette.PlaceholderText, "#6b7d75"),
                        (QPalette.ToolTipBase, "#ffffff"), (QPalette.ToolTipText, "#10261e")):
        palette.setColor(role, QColor(color))
    app.setPalette(palette)
    for ttf in (Path(getattr(sys, "_MEIPASS", db.BASE)) / "fonts").glob("*.ttf"):
        QFontDatabase.addApplicationFont(str(ttf))  # bundled Bengali font
    font = app.font()
    font.setPointSizeF(10 * ZOOM)
    app.setFont(font)
    app.setStyleSheet(QSS)
    try:
        db.init()
    except Exception as error:
        QMessageBox.critical(None, t("dberr"), f"{error}\n\n{t('dbhelp')}")
        return
    window = App()
    window.showMaximized()
    app.exec()


if __name__ == "__main__":
    main()
