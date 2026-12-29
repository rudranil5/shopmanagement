"""Shop Till (Qt): stock and billing, English and Bengali. Run: python app.py"""
import configparser
import csv
import decimal
import functools
import html
import json
import re
import sys
from datetime import date, datetime
from decimal import Decimal, InvalidOperation
from pathlib import Path

from PySide6.QtCore import Qt, QStringListModel, QTimer, QSize, QMarginsF
from PySide6.QtGui import (QBrush, QColor, QFont, QFontDatabase, QKeySequence, QPalette, QShortcut,
                           QTextDocument, QIcon, QPixmap, QMovie)
from PySide6.QtPrintSupport import QPrintPreviewDialog, QPrinter
from PySide6.QtWidgets import (QAbstractItemView, QApplication, QButtonGroup, QComboBox, QCompleter, QDoubleSpinBox, QFileDialog, QFrame,
                               QGridLayout, QGroupBox, QHBoxLayout, QHeaderView, QInputDialog, QLabel,
                               QLineEdit, QMainWindow, QMessageBox, QPushButton, QSpinBox, QStackedWidget,
                               QTableWidget, QTableWidgetItem, QVBoxLayout, QWidget, QSplashScreen, QDialog)

import db
import strings
import auth
import sales_summary
from strings import t
import math
import time

from PySide6.QtCore import (QEasingCurve, QEventLoop, QPointF, QPropertyAnimation,
                            QRectF, QThread, Signal)
from PySide6.QtGui import (QLinearGradient, QPainter, QPainterPath, QPen,
                           QRadialGradient, QPageSize, QPageLayout)


import os
import logging
import shutil
import configparser
from pathlib import Path


def resource_path(relative_path):
    if getattr(sys, "frozen", False):
        base_path = Path(sys._MEIPASS)
    else:
        base_path = Path(__file__).resolve().parent

    return base_path / relative_path



APP_DATA = Path(os.getenv("APPDATA", Path.home())) / "ShopTill"
APP_DATA.mkdir(parents=True, exist_ok=True)

CONFIG_FILE = APP_DATA / "config.ini"

# Update this value for every public Dokaan release.
APP_VERSION = "1.0.0"
DEVELOPER_NAME = "Rudrdanil"
DEVELOPER_EMAIL = "e.camerapid@gmail.com"

if not CONFIG_FILE.exists():
    shutil.copy2(resource_path("config.ini"), CONFIG_FILE)
# Restrict the config file to the current OS user on POSIX systems.
if os.name != "nt":
    try:
        os.chmod(CONFIG_FILE, 0o600)
    except OSError:
        pass

config = configparser.ConfigParser()
config.read(CONFIG_FILE)





GREEN, GOLD = "#0f5c43", "#f2b01e"
ZOOM = 1.3  # screen size of everything: 1.0 = small, 1.3 = default, 1.5 = large, 1.8 = very large
STATE = {"low": "#ffe3b0", "out": "#ffc9c4"}
KEYS = ["billing", "stockin", "stock", "batches", "trans"]
FIELDS = ["barcode", "name", "category", "company", "batch_code", "serial_no", "weight", "unit", "qty",
          "buy", "mrp", "sell", "expiry", "reorder", "supplier", "invoice_no", "remarks"]
PRODUCT_FIELDS = ("barcode", "name", "category", "company", "weight", "unit", "reorder")
MODE_FIELDS = ("qty", "buy", "mrp", "sell", "reorder")
COMMON_FIELDS = tuple(k for k in FIELDS if k not in MODE_FIELDS)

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
QPushButton#seg {{ background:#dcebe4; color:#10261e; padding:9px 22px; }}
QPushButton#seg:checked {{ background:{GOLD}; color:black; }}
QLineEdit:read-only {{ background:#e6efea; color:#3d5248; }}
QAbstractSpinBox {{ background:#fff3c4; padding:2px 4px; }}
QPushButton#modeChoice {{ background:#e2ebe6; color:#17362a; border:1px solid #c5d4cc; }}
QPushButton#modeChoice:checked {{ background:{GOLD}; color:#1b241f; border:1px solid #d59a13; }}
QGroupBox {{ border:1px solid #b9c9c1; border-radius:8px; margin-top:12px; padding:10px; font-weight:700; }}
QGroupBox#stockModePanel:disabled {{ color:#a4aea8; background:#edf1ee; border-color:#d9e0dc; }}
QGroupBox#stockModePanel:disabled QLabel {{ color:#a4aea8; }}
QGroupBox#stockModePanel:disabled QLineEdit, QGroupBox#stockModePanel:disabled QComboBox {{ background:#f2f4f3; color:#aab3ae; border-color:#e0e5e2; }}
QAbstractSpinBox QLineEdit {{ background:transparent; border:0; padding:0; }}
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
    return f"{plain(row['weight'])} {row['unit']}" if row.get("weight") is not None else ""


def line_amount(item, entered):
    """Loose weight prices are per 100 g; entered stock quantity is stored in grams."""
    factor = Decimal(entered) / Decimal(100) if item.get("item_mode") == "loose_weight" else Decimal(entered)
    return Decimal(str(item["sell"])) * factor


def line_mrp(item, entered):
    factor = Decimal(entered) / Decimal(100) if item.get("item_mode") == "loose_weight" else Decimal(entered)
    return Decimal(str(item["mrp"])) * factor


def kg_text(grams):
    value = (Decimal(str(grams)) / Decimal(1000)).quantize(Decimal("0.001"))
    return format(value.normalize(), "f")


def quantity_text(item, amount):
    """A user-facing stock quantity; weighted values are stored internally as grams."""
    amount = int(amount)
    mode = item.get("item_mode", "regular")
    if mode == "loose_weight":
        return f"{amount:,} {t('gram_short')} ({kg_text(amount)} {t('kg_short')})"
    if mode == "loose_qty":
        return f"{amount:,} {t('piece_short')}"
    return f"{amount:,} {t('unit_short')}"


def price_basis_text(item):
    mode = item.get("item_mode", "regular")
    if mode == "loose_weight":
        return t("price_per_100g")
    if mode == "loose_qty":
        return t("price_per_piece")
    return ""


def price_basis_short(item):
    mode = item.get("item_mode", "regular")
    if mode == "loose_weight":
        return t("price_per_100g_short")
    if mode == "loose_qty":
        return t("price_per_piece_short")
    return ""


def safe(fn):
    @functools.wraps(fn)
    def run(self, *_):
        try:
            fn(self)
        except Exception as e:
            logging.getLogger("Dokaan").exception("Unhandled UI action")
            QMessageBox.critical(self, "Dokaan", f"{e}\n\nDetails were saved to log.txt.")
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
    cfg.read(db.CONFIG_FILE, encoding="utf-8")
    s = cfg["shop"] if cfg.has_section("shop") else {}
    return s.get("name", "Shop Till"), s.get("address", ""), s.get("phone", "")


def csv_value(text):
    """Spreadsheet-friendly cell: money without symbols, and nothing that starts a formula."""
    text = str(text)
    m = re.fullmatch(r"₹([\d,]+(?:\.\d+)?)", text)
    if m:
        return m.group(1).replace(",", "")
    if text and text[0] in "=+-@" and not re.fullmatch(r"[-+]?[\d.]+", text):
        return "'" + text
    return text


def search_box():
    s = QLineEdit()
    s.setPlaceholderText(t("search"))
    return s


class App(QMainWindow):
    def __init__(self, user):
        super().__init__()
        self.user = user
        self.setWindowTitle(f"Dokaan — {user['username']} ({user['role'].title()})")
        self.bill = {}  # lines of the bill being made: batch id -> [copy of batch row, qty]
        self.forced = set()  # lines the seller agreed to sell below the warning level
        self.last_id = None  # the line added last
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
        title = QLabel("Dokaan")
        title.setStyleSheet("color:white; font-size:20pt; font-weight:700; padding:12px 6px;")
        sl.addWidget(title)
        self.nav = []
        for n, key in enumerate(KEYS):
            b = button(f"{t(key)}   F{n + 1}", lambda _=False, i=n: self.show_page(i), "nav")
            b.setCheckable(True)
            self.nav.append(b)
            sl.addWidget(b)
        if self.user["role"] != "admin":
            self.nav[1].hide()
            self.nav[3].hide()
        sl.addStretch()
        if self.user["role"] == "admin":
            self.admin_toggle = button(t("admin_control"), self.toggle_admin_control, "nav")
            self.admin_toggle.setCheckable(True)
            sl.addWidget(self.admin_toggle)
            self.admin_panel = QFrame()
            self.admin_panel.setStyleSheet("QFrame { background:#0b4a37; border-radius:7px; }")
            admin_layout = QVBoxLayout(self.admin_panel)
            admin_layout.setContentsMargins(6, 5, 6, 5)
            admin_layout.setSpacing(3)
            for key, slot in (("manage_users", self.manage_users), ("audit_log", self.view_audit),
                              ("backup_database", self.backup_database), ("restore_database", self.restore_database)):
                admin_layout.addWidget(button(t(key), slot, "nav"))
            self.admin_panel.hide()
            sl.addWidget(self.admin_panel)
        sl.addWidget(button(t("change_password"), self.change_password, "nav"))
        sl.addWidget(button(t("logout"), self.logout, "nav"))
        sl.addWidget(button(t("language_toggle"), self.toggle_lang, "gold"))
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

    def toggle_admin_control(self):
        if hasattr(self, "admin_panel"):
            visible = not self.admin_panel.isVisible()
            self.admin_panel.setVisible(visible)
            self.admin_toggle.setChecked(visible)

    def manage_users(self):
        auth.UserManager(self.user, self).exec()

    def change_password(self):
        auth.ChangePasswordDialog(self.user, self).exec()

    def logout(self):
        if QMessageBox.question(self, "Logout", "Log out of Dokaan now?", QMessageBox.Yes | QMessageBox.No) == QMessageBox.Yes:
            db.audit(self.user["user_id"], "logout", "")
            QApplication.quit()

    def view_audit(self):
        auth.AuditViewer(self).exec()

    def backup_database(self):
        try:
            auth.backup_database(self)
        except Exception as exc:
            QMessageBox.critical(self, "Backup failed", str(exc))

    def restore_database(self):
        try:
            auth.restore_database(self)
        except Exception as exc:
            QMessageBox.critical(self, "Restore failed", str(exc))

    def toggle_lang(self):
        strings.toggle()
        self.build_ui(self.cur)

    def show_page(self, i):
        if self.user["role"] != "admin" and i in (1, 3):
            QMessageBox.warning(self, "Dokaan", "Administrator permission is required for this section.")
            return
        self.cur = i
        self.stack.setCurrentIndex(i)
        for k, b in enumerate(self.nav):
            b.setChecked(k == i)
        try:
            (self.scan.setFocus, self.common_fields["barcode"].setFocus, self.load_stock,
             self.load_batches, self.load_trans)[i]()
        except Exception as e:
            logging.getLogger("Dokaan").exception("Unhandled UI action")
            QMessageBox.critical(self, "Dokaan", f"{e}\n\nDetails were saved to log.txt.")

    # ---------- Billing ----------
    def build_billing(self):
        v = self.v
        self.scan = QLineEdit()
        self.scan.setPlaceholderText(t("scan"))
        self.scan.setStyleSheet("font-size:16pt; padding:10px;")
        self.scan.returnPressed.connect(self.add_item)
        self.sugg = QStringListModel()
        self.sugg_rows = {}  # list text -> (batch rows, name)
        self.completer = QCompleter(self.sugg, self.scan)
        self.completer.setCaseSensitivity(Qt.CaseInsensitive)
        self.completer.setCompletionMode(QCompleter.UnfilteredPopupCompletion)
        self.completer.setMaxVisibleItems(8)
        self.completer.activated[str].connect(lambda text: QTimer.singleShot(0, lambda: self.pick_suggestion(text)))
        self.scan.setCompleter(self.completer)
        self.sugg_timer = QTimer(self)
        self.sugg_timer.setSingleShot(True)
        self.sugg_timer.setInterval(150)
        self.sugg_timer.timeout.connect(self.refresh_suggestions)
        self.auto_timer = QTimer(self)  # an exact barcode / product ID that stays typed is chosen by itself
        self.auto_timer.setSingleShot(True)
        self.auto_timer.setInterval(450)
        self.auto_timer.timeout.connect(self.auto_select)
        self.scan.textChanged.connect(lambda _text: (self.auto_timer.stop(), self.sugg_timer.start()))
        v.addWidget(self.scan)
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
        self.bill_table = make_table([t(k) for k in ("item", "batch", "qty_unit", "mrp", "price", "amount", "stock_left")])
        self.bill_table.verticalHeader().setDefaultSectionSize(int(36 * ZOOM))
        head = self.bill_table.horizontalHeader()
        head.setStretchLastSection(False)
        head.setSectionResizeMode(0, QHeaderView.Stretch)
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

    @safe
    def add_item(self):
        """Enter in the box. A barcode / ID (or a scanner) adds one piece and stays ready for the next scan."""
        text = self.scan.text().strip()
        if not text or text in self.sugg_rows:  # (a pick from the list is handled by pick_suggestion)
            return
        self.scan.clear()
        self.auto_timer.stop()
        rows = db.sellable(text)
        if not rows:  # not a barcode or ID: try the start of a name
            rows = db.sellable_by_name(text)
            found = {r["pid"]: r["name"] for r in rows}
            if len(found) > 1:
                raise ValueError(t("e_many", "\n".join(f"{p}  {n}" for p, n in list(found.items())[:8])))
        self.put(rows, 100 if rows and rows[0].get("item_mode") == "loose_weight" else 1, text)
        self.scan.setFocus()

    def choose(self, rows, label):
        """An item was chosen: add one piece, then put the cursor in its Qty box."""
        try:
            self.auto_timer.stop()
            self.completer.popup().hide()
            self.scan.clear()
            if self.put(rows, 100 if rows and rows[0].get("item_mode") == "loose_weight" else 1, label):
                self.edit_qty(self.last_id)
            else:
                self.scan.setFocus()
        except Exception as e:
            logging.getLogger("Dokaan").exception("Unhandled UI action")
            QMessageBox.critical(self, "Dokaan", f"{e}\n\nDetails were saved to log.txt.")
            self.scan.setFocus()

    def pick_suggestion(self, text):
        entry = self.sugg_rows.get(text)
        if entry is not None:
            self.choose(*entry)

    def auto_select(self):
        text = self.scan.text().strip()
        if text and text not in self.sugg_rows:
            rows = db.sellable(text)
            if rows:
                self.choose(rows, text)

    def edit_qty(self, bid):
        spin = self.qty_spinboxes.get(bid)
        if spin is not None:
            spin.setFocus()
            spin.selectAll()

    def back_to_scan(self):
        QTimer.singleShot(0, self.scan.setFocus)

    def put(self, rows, count, label):
        """Adds `count` pieces from `rows` (oldest batch first) to the bill. False if the seller said no."""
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
                if not self.confirm_low(b["name"], left, b["reorder"], b):
                    return False
                agreed.add(b["id"])
        self.forced |= agreed
        for b, take in plan:
            self.bill.setdefault(b["id"], [dict(b), 0])[1] += take
        self.last_id = plan[-1][0]["id"]
        self.draw_bill()
        return True

    def set_qty(self, bid, text):
        line = self.bill[bid]
        batch = line[0]
        if not text.isdecimal():
            raise ValueError(t("e_qty"))
        n = int(text)
        if n > batch["qty_left"]:
            raise ValueError(t("e_notenough", batch["name"]))
        left = batch["qty_left"] - n
        if n > line[1] and left < batch["reorder"] and bid not in self.forced:
            if self.confirm_low(batch["name"], left, batch["reorder"], batch):
                self.forced.add(bid)
            else:
                n = line[1]
        if n:
            line[1] = n
        else:
            del self.bill[bid]

    def ask(self, title, text, default_yes=False):
        box = QMessageBox(QMessageBox.Warning, title, text, parent=self)
        yes = box.addButton(t("yes"), QMessageBox.YesRole)
        no = box.addButton(t("no"), QMessageBox.NoRole)
        box.setDefaultButton(yes if default_yes else no)
        box.exec()
        return box.clickedButton() is yes

    def confirm_low(self, name, left, level, item=None):
        if item is not None:
            left = quantity_text(item, left)
            level = quantity_text(item, level)
        return self.ask(t("warn_t"), t("warn_low", name, left, level))

    def refresh_suggestions(self):
        text = self.scan.text().strip()
        if not text or " · " in text:  # empty, or the popup is previewing a choice
            return
        try:
            rows = db.suggest(text)
        except Exception:
            return
        low = text.lower()
        self.sugg_rows = {}
        for r in rows[:15]:  # one line per batch, so batches with different prices stay apart
            parts = [r["product_id"], r["name"], r["company"], r["batch_code"],
                     f"S/N {r['serial_no']}" if r["serial_no"] else "", money(r["sell"]),
                     f"{t('left')} {quantity_text(r, r['qty_left'])}"]
            label = " · ".join(p for p in parts if p)
            if label in self.sugg_rows:
                label += f" · #{r['id']}"
            self.sugg_rows[label] = ([r], r["name"])
        self.sugg.setStringList(list(self.sugg_rows))
        if rows and self.scan.hasFocus():
            self.completer.complete()
        exact = [r for r in rows if low in (r["barcode"].lower(), r["product_id"].lower())]
        longer = [r for r in rows if r not in exact and (r["barcode"].lower().startswith(low)
                                                           or r["product_id"].lower().startswith(low))]
        if exact and not longer:  # nothing else could still be meant: choose it after a short pause
            self.auto_timer.start()

    def qty_changed(self, bid, value):
        try:
            self.set_qty(bid, str(value))
        except Exception as e:
            QTimer.singleShot(0, lambda m=str(e): QMessageBox.critical(self, "Shop Till", m))
            QTimer.singleShot(0, self.redraw_bill)
            return
        if bid not in self.bill or self.bill[bid][1] != value:  # removed, or the seller said no
            QTimer.singleShot(0, self.redraw_bill)
        else:
            self.style_row(list(self.bill).index(bid))
            self.draw_totals()

    def price_changed(self, bid, value):
        self.bill[bid][0]["sell"] = Decimal(str(round(value, 2)))  # for this bill only
        self.style_row(list(self.bill).index(bid))
        self.draw_totals()

    def redraw_bill(self):
        self.draw_bill()
        self.scan.setFocus()

    @safe
    def remove_one(self):
        bid = picked(self.bill_table)
        if bid in self.bill:
            step = 100 if self.bill[bid][0].get("item_mode") == "loose_weight" else 1
            self.bill[bid][1] = max(0, self.bill[bid][1] - step)
            if self.bill[bid][1] == 0:
                del self.bill[bid]
        self.draw_bill()

    @safe
    def clear_bill(self):
        self.bill.clear()
        self.forced.clear()
        self.draw_bill()

    def draw_bill(self):
        fill(self.bill_table, [(i, (b["name"], b["batch_code"], quantity_text(b, q),
                                    ("—" if b.get("item_mode") in ("loose_qty", "loose_weight") else money(line_mrp(b, q))),
                                    money(b["sell"]) + (f" {price_basis_text(b)}" if price_basis_text(b) else ""),
                                    money(line_amount(b, q)), quantity_text(b, b["qty_left"] - q)))
                               for i, (b, q) in self.bill.items()], right=(3, 5, 6))
        self.qty_spinboxes = {}
        self.qty_equiv_labels = {}
        for r, (bid, (b, q)) in enumerate(self.bill.items()):
            weight_mode = b.get("item_mode") == "loose_weight"
            qty_cell = QWidget()
            qty_layout = QHBoxLayout(qty_cell)
            qty_layout.setContentsMargins(2, 0, 2, 0)
            qty_layout.setSpacing(4)
            qty = QSpinBox()
            qty.setRange(0, b["qty_left"])
            qty.setMinimumWidth(int((120 if weight_mode else 82) * ZOOM))
            qty.setValue(q)
            qty.setSuffix(" " + t("gram_short" if weight_mode else
                                  "piece_short" if b.get("item_mode") == "loose_qty" else "unit_short"))
            qty.setToolTip(t("billing_weight_tooltip") if weight_mode else t("billing_units_tooltip"))
            qty.setKeyboardTracking(False)
            qty.valueChanged.connect(lambda value, i=bid: self.qty_changed(i, value))
            qty.lineEdit().returnPressed.connect(self.back_to_scan)
            qty_layout.addWidget(qty)
            self.qty_spinboxes[bid] = qty
            if weight_mode:
                equiv = QLabel(f"({kg_text(q)} {t('kg_short')})")
                equiv.setStyleSheet("color:#536b60; font-size:9pt;")
                qty_layout.addWidget(equiv)
                self.qty_equiv_labels[bid] = equiv
            self.bill_table.setCellWidget(r, 2, qty_cell)

            price = QDoubleSpinBox()
            price.setDecimals(2)
            price.setMinimumWidth(int(145 * ZOOM))
            price.setPrefix("₹")
            basis = price_basis_short(b)
            if basis:
                price.setSuffix(" " + basis)
            price.setRange(0, max(float(b["mrp"]), float(b["sell"]) * 10,
                                  1000000 if b.get("item_mode") in ("loose_qty", "loose_weight") else 0))
            price.setSingleStep(1)
            price.setValue(float(b["sell"]))
            price.setKeyboardTracking(False)
            price.valueChanged.connect(lambda value, i=bid: self.price_changed(i, value))
            price.lineEdit().returnPressed.connect(self.back_to_scan)
            self.bill_table.setCellWidget(r, 4, price)
            self.style_row(r)
        self.draw_totals()

    def style_row(self, r):
        bid = list(self.bill)[r]
        b, q = self.bill[bid]
        self.bill_table.item(r, 5).setText(money(line_amount(b, q)))
        left = b["qty_left"] - q
        cell = self.bill_table.item(r, 6)
        cell.setText(quantity_text(b, left))
        low = left < b["reorder"]
        cell.setForeground(QColor("#c0261d") if low else QBrush())
        cell.setBackground(QColor(STATE["out"]) if low else QBrush())
        equiv = self.qty_equiv_labels.get(bid)
        if equiv is not None:
            equiv.setText(f"({kg_text(q)} {t('kg_short')})")

    def draw_totals(self):
        mrp = sum((line_mrp(b, q) for b, q in self.bill.values()), Decimal(0))
        total = sum((line_amount(b, q) for b, q in self.bill.values()), Decimal(0))
        pct = (mrp - total) / mrp * 100 if mrp else 0
        low = [f"{b['name']} ({quantity_text(b, b['qty_left'] - q)})" for b, q in self.bill.values() if b["qty_left"] - q < b["reorder"]]
        self.warn.setText(t("warn_line", ", ".join(low)) if low else "")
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
            qty_label = quantity_text(i, i["qty"])
            amount = line_amount(i, i["qty"])
            basis = price_basis_text(i)
            price_label = money(i["sell"]) + (f" {basis}" if basis else "")
            mrp_label = "—" if i.get("item_mode") in ("loose_qty", "loose_weight", "loose") else money(i["mrp"])
            rows += (f"<tr><td>{n}</td><td>{esc(i['name'] + size)}</td><td align='center'>{qty_label}</td>"
                     f"<td align='right'>{mrp_label}</td><td align='right'>{price_label}</td>"
                     f"<td align='right'>{money(amount)}</td></tr>")
        heads = "".join(f"<th align='{al}'>{t(k) if k else '#'}</th>" for k, al in (
            ("", "left"), ("item", "left"), ("qty_unit", "center"), ("mrp", "right"), ("price", "right"), ("amount", "right")))
        mrp, total = bill["mrp_total"], bill["total"]
        saved = mrp - total
        pct = saved / mrp * 100 if mrp else 0
        who = f"{t('r_cust')}: {esc(bill['customer'])}" if bill["customer"] else ""
        mode = t(bill["pay_mode"]) if bill["pay_mode"] in ("Cash", "Card", "UPI") else ""
        return f"""
<h1 align='center' style='margin:0; font-size:20pt; font-weight:800'>Dokaan</h1>
<h3 align='center' style='margin:2px 0 0 0'>{esc(name)}</h3>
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
        # Standard A4 paper. The document paginates naturally for long receipts.
        printer.setPageSize(QPageSize(QPageSize.A4))
        printer.setPageOrientation(QPageLayout.Portrait)
        printer.setPageMargins(QMarginsF(5, 5, 5, 5), QPageLayout.Millimeter)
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
        self.chosen = None
        self.find_rows = {}
        top = QHBoxLayout()
        group = QButtonGroup(self)
        self.seg = {}
        for is_new, key in ((True, "mode_new"), (False, "mode_old")):
            b = QPushButton(t(key))
            self.seg[is_new] = b
            b.setObjectName("seg")
            b.setCheckable(True)
            b.setChecked(is_new)
            b.clicked.connect(lambda _=False, n=is_new: self.set_mode(n))
            group.addButton(b)
            top.addWidget(b)
        top.addStretch()
        top.addWidget(button(t("template_csv"), self.save_template))
        top.addWidget(button(t("import_csv"), self.import_csv))
        self.v.addLayout(top)
        self.mode_hint = QLabel()
        self.pid_label = QLabel()
        self.pid_label.setStyleSheet("font-weight:700;")
        self.v.addWidget(self.mode_hint)
        self.v.addWidget(self.pid_label)

        # The three choices retain the existing product modes, while the two
        # measurement cards below make it obvious which stock inputs are active.
        mode_row = QHBoxLayout()
        mode_row.addWidget(QLabel(t("stock_measure_by")))
        self.item_mode = QComboBox(self)
        self.item_mode.addItem(t("mode_regular"), "regular")
        self.item_mode.addItem(t("mode_units"), "loose_qty")
        self.item_mode.addItem(t("mode_weight"), "loose_weight")
        self.item_mode.hide()  # state model; the visible segmented buttons are below
        self.mode_buttons = {}
        mode_group = QButtonGroup(self)
        mode_group.setExclusive(True)
        for index, mode in enumerate(("regular", "loose_qty", "loose_weight")):
            label = (t("mode_regular"), t("mode_units"), t("mode_weight"))[index]
            b = QPushButton(label)
            b.setObjectName("modeChoice")
            b.setCheckable(True)
            b.setChecked(index == 0)
            b.clicked.connect(lambda _=False, m=mode: self.select_item_mode(m))
            mode_group.addButton(b)
            mode_row.addWidget(b)
            self.mode_buttons[mode] = b
        mode_row.addStretch()
        self.v.addLayout(mode_row)
        self.item_mode.currentIndexChanged.connect(self.update_loose_fields)

        # Product details stay separate from the way stock is measured. In
        # particular, changing to weight mode never overwrites the product Unit.
        self.common_fields = {}
        self.fields = {}
        common_grid = QGridLayout()
        for n, key in enumerate(COMMON_FIELDS):
            r, c = divmod(n, 3)
            span = 1
            if key == "remarks":
                r, c, span = (len(COMMON_FIELDS) + 2) // 3, 0, 3
            label = QLabel(t("f_" + key))
            if key == "unit":
                w = QComboBox()
                w.addItems(["g", "kg", "ml", "L", "pcs"])
            else:
                w = QLineEdit()
            common_grid.addWidget(label, r * 2, c)
            common_grid.addWidget(w, r * 2 + 1, c, 1, span)
            self.common_fields[key] = w
        self.v.addLayout(common_grid)

        self.mode_fields = {"units": {}, "weight": {}}
        self.mode_groups = {}
        mode_layout = QHBoxLayout()
        definitions = {
            "units": ("units_section_title", "hint_units_section", {
                "qty": "qty_units_label", "buy": "buy_units_label", "mrp": "mrp_units_label",
                "sell": "sell_units_label", "reorder": "reorder_units_label"}),
            "weight": ("weight_section_title", "hint_weight_section", {
                "qty": "qty_weight_label", "buy": "buy_weight_label",
                "sell": "sell_weight_label", "reorder": "reorder_weight_label"}),
        }
        for mode_key, (title_key, hint_key, labels) in definitions.items():
            box = QGroupBox(t(title_key))
            box.setObjectName("stockModePanel")
            grid = QGridLayout(box)
            for n, (field_key, label_key) in enumerate(labels.items()):
                r, c = divmod(n, 2)
                grid.addWidget(QLabel(t(label_key)), r * 2, c)
                w = QLineEdit()
                grid.addWidget(w, r * 2 + 1, c)
                self.mode_fields[mode_key][field_key] = w
            hint = QLabel(t(hint_key))
            hint.setWordWrap(True)
            hint.setStyleSheet("color:#536b60; font-weight:400; padding-top:4px;")
            grid.addWidget(hint, 6, 0, 1, 2)
            self.mode_groups[mode_key] = box
            mode_layout.addWidget(box, 1)
        self.v.addLayout(mode_layout)

        self.finders = {}
        self.find_key = "name"
        self.find_timer = QTimer(self)
        self.find_timer.setSingleShot(True)
        self.find_timer.setInterval(150)
        self.find_timer.timeout.connect(self.refresh_products)
        for key in ("barcode", "name"):
            model = QStringListModel()
            comp = QCompleter(model, self.common_fields[key])
            comp.setCaseSensitivity(Qt.CaseInsensitive)
            comp.setCompletionMode(QCompleter.UnfilteredPopupCompletion)
            comp.activated[str].connect(lambda text: QTimer.singleShot(0, lambda: self.pick_product(text)))
            self.common_fields[key].setCompleter(comp)
            self.common_fields[key].textChanged.connect(lambda _text, k=key: self.typed(k))
            self.finders[key] = model
        self.common_fields["barcode"].returnPressed.connect(self.barcode_enter)
        self.common_fields["name"].returnPressed.connect(self.name_enter)
        row = QHBoxLayout()
        row.addStretch()
        row.addWidget(button(t("clear_form"), lambda: self.set_mode(self.mode_new)))
        self.save_btn = button(t("save"), self.save_stock, "gold")
        row.addWidget(self.save_btn)
        self.v.addLayout(row)
        self.v.addStretch()
        self.set_mode(True)

    def select_item_mode(self, mode):
        index = self.item_mode.findData(mode)
        if index >= 0:
            self.item_mode.setCurrentIndex(index)

    def update_loose_fields(self):
        mode = self.item_mode.currentData()
        active_panel = "weight" if mode == "loose_weight" else "units"
        self.mode_groups["units"].setEnabled(active_panel == "units" and (self.mode_new or self.chosen is not None))
        self.mode_groups["weight"].setEnabled(active_panel == "weight" and (self.mode_new or self.chosen is not None))
        # MRP applies only to regular, unit-counted goods. Both loose modes
        # intentionally do not use MRP.
        if "mrp" in self.mode_fields["units"]:
            # Disable MRP for loose items without clearing the value. If the user
            # switches back to Regular, their previously entered MRP is retained.
            self.mode_fields["units"]["mrp"].setEnabled(mode == "regular" and (self.mode_new or self.chosen is not None))
        self.fields = dict(self.common_fields)
        self.fields.update(self.mode_fields[active_panel])
        can_choose = bool(self.mode_new)
        for m, b in self.mode_buttons.items():
            b.setEnabled(can_choose)
            b.setChecked(m == mode)
        # Re-apply disabled appearance after mode/record changes.
        if not (self.mode_new or self.chosen is not None):
            for box in self.mode_groups.values():
                box.setEnabled(False)

    def set_locked(self, keys, locked):
        for k in keys:
            w = self.fields.get(k)
            if w is None:
                continue
            w.setEnabled(not locked) if isinstance(w, QComboBox) else w.setReadOnly(locked)

    def set_mode(self, new):
        """New item or Existing item; clears fields and locks entry until selection."""
        self.mode_new = new
        self.chosen = None
        self.seg[new].setChecked(True)
        for w in self.common_fields.values():
            if isinstance(w, QComboBox):
                w.setCurrentText("g")
                w.setEnabled(True)
            else:
                w.clear()
                w.setReadOnly(False)
        for mode_map in self.mode_fields.values():
            for w in mode_map.values():
                w.clear()
                w.setReadOnly(False)
                w.setEnabled(True)
        self.item_mode.setCurrentIndex(0)
        self.update_loose_fields()
        for model in self.finders.values():
            model.setStringList([])
        if not new:
            for key, w in self.common_fields.items():
                if key not in ("barcode", "name"):
                    w.setEnabled(False) if isinstance(w, QComboBox) else w.setReadOnly(True)
            for mode_map in self.mode_fields.values():
                for w in mode_map.values():
                    w.setReadOnly(True)
                    w.setEnabled(False)
        self.save_btn.setEnabled(new)
        self.mode_hint.setText(t("hint_new" if new else "hint_old"))
        self.pid_label.setText("")
        self.common_fields["barcode"].setFocus()

    def set_field(self, key, value):
        w = self.fields.get(key)
        if w is None:
            return
        if key == "unit":
            w.setCurrentText(value or "g")
        else:
            w.setText("" if value is None else plain(value) if isinstance(value, Decimal) else str(value))

    def typed(self, key):
        self.find_key = key
        self.find_timer.start()

    def refresh_products(self):
        key = self.find_key
        model = self.finders[key]
        text = self.fields[key].text().strip()
        if self.mode_new or self.chosen is not None or not text or " · " in text:
            model.setStringList([])
            return
        try:
            rows = db.find_products(text)
        except Exception:
            return
        self.find_rows = {" · ".join(p for p in (r["code"], r["name"], r["company"], r["barcode"]) if p): r
                          for r in rows}
        model.setStringList(list(self.find_rows))
        if rows and self.fields[key].hasFocus():
            self.fields[key].completer().complete()

    def pick_product(self, text):
        row = self.find_rows.get(text)
        if row is not None and not self.mode_new:
            self.use_product(row)

    def use_product(self, row):
        """An existing item was chosen: fill in its details, lock them, and open the batch fields."""
        self.chosen = row
        mode = row.get("item_mode", "regular")
        self.item_mode.setCurrentIndex(max(0, self.item_mode.findData(mode)))
        self.update_loose_fields()
        self.item_mode.setEnabled(False)
        for k in PRODUCT_FIELDS:
            self.set_field(k, row[k])
        last = db.last_batch(row["product_id"])
        if last:
            for k in ("supplier", "buy", "mrp", "sell"):
                self.set_field(k, last[k])
        self.update_loose_fields()
        for w in self.common_fields.values():
            if isinstance(w, QComboBox):
                w.setEnabled(True)
            else:
                w.setReadOnly(False)
        for mode_map in self.mode_fields.values():
            for w in mode_map.values():
                w.setReadOnly(False)
                w.setEnabled(True)
        self.set_locked(PRODUCT_FIELDS, True)
        if "mrp" in self.fields and mode != "regular":
            self.fields["mrp"].setEnabled(False)
        self.save_btn.setEnabled(True)
        self.pid_label.setText(t("pid_is", row["code"]))
        self.fields["qty"].setFocus()

    @safe
    def barcode_enter(self):
        text = self.common_fields["barcode"].text().strip()
        if self.chosen is not None:
            return self.fields["qty"].setFocus()
        if not self.mode_new and text in self.find_rows:
            return self.use_product(self.find_rows[text])
        row = db.find_product_exact(text) if text else None
        if self.mode_new:
            if row:
                raise ValueError(t("e_dupe", row["code"], row["name"]))
            self.common_fields["name"].setFocus()
        elif row:
            self.use_product(row)
        else:
            raise ValueError(t("e_none"))

    @safe
    def name_enter(self):
        text = self.common_fields["name"].text().strip()
        if not self.mode_new and self.chosen is None and text in self.find_rows:
            self.use_product(self.find_rows[text])
        else:
            self.common_fields["category"].setFocus()

    def parse_stock(self, d):
        """Checks one stock entry (form or CSV row, all text) and returns (product, batch)."""
        if not d["name"]:
            raise ValueError(t("e_name"))
        item_mode = self.item_mode.currentData()
        try:
            entered_qty = Decimal(str(d.get("qty", "")).strip())
            if not entered_qty.is_finite() or entered_qty <= 0:
                raise InvalidOperation
            if item_mode != "loose_weight" and entered_qty != entered_qty.to_integral_value():
                raise InvalidOperation
        except (InvalidOperation, ValueError):
            raise ValueError(t("e_qty"))
        try:
            if d.get("reorder", "").strip():
                reorder_value = Decimal(d["reorder"])
                if not reorder_value.is_finite() or reorder_value < 0:
                    raise InvalidOperation
            else:
                reorder_value = Decimal(5)
        except (InvalidOperation, ValueError):
            raise ValueError(t("e_num", d.get("reorder", "")))
        # Weight stock is entered in kg and stored in grams so billing can deduct grams.
        qty = int((entered_qty * Decimal(1000)).to_integral_value()) if item_mode == "loose_weight" else int(entered_qty)
        reorder = int((reorder_value * Decimal(1000)).to_integral_value()) if item_mode == "loose_weight" else int(reorder_value)
        prices = {k: num(d.get(k, "0") or "0") for k in ("buy", "mrp", "sell")}
        if item_mode in ("loose_qty", "loose_weight"):
            prices["mrp"] = Decimal("0.00")
        elif prices["sell"] > prices["mrp"]:
            raise ValueError(t("e_mrp"))
        try:
            expiry = date.fromisoformat(d["expiry"]) if d["expiry"] else None
        except ValueError:
            raise ValueError(t("e_date"))
        product = dict(barcode=d["barcode"] or None, name=d["name"], category=d["category"],
                       company=d["company"], weight=num(d.get("weight", ""), "0.001", True),
                       unit=(d.get("unit") or "g"), item_mode=item_mode, reorder=reorder)
        batch = dict(supplier=d["supplier"], invoice_no=d["invoice_no"], serial_no=d["serial_no"], qty=qty,
                     qty_left=qty, expiry=expiry, remarks=d["remarks"], **prices,
                     batch_code=d["batch_code"] or f"B{datetime.now():%y%m%d%H%M%S}")
        return product, batch

    @safe
    def save_stock(self):
        if not self.mode_new and self.chosen is None:
            raise ValueError(t("e_pick"))
        d = {k: (w.currentText() if isinstance(w, QComboBox) else w.text().strip())
             for k, w in self.fields.items()}
        product, batch = self.parse_stock(d)
        if self.mode_new:
            taken = db.find_product_exact(product["barcode"]) if product["barcode"] else None
            if taken:
                raise ValueError(t("e_dupe", taken["code"], taken["name"]))
            same = db.same_product(product["name"], product["company"])
            if same and same.get("item_mode", "regular") != product["item_mode"]:
                raise ValueError(t("e_mode_mismatch", same["code"]))
            if same and self.ask(t("warn_same_t"), t("warn_same", same["code"]), True):
                pid = db.add_stock(batch, product_id=same["product_id"])
            else:
                try:
                    pid = db.add_stock(batch, product=product)
                except db.BarcodeTaken as e:
                    raise ValueError(t("e_dupe", *e.args))
        else:
            pid = db.add_stock(batch, product_id=self.chosen["product_id"])
        added_quantity = quantity_text(product, batch["qty"])
        self.set_mode(self.mode_new)
        QMessageBox.information(self, t("saved"), t("added", added_quantity, d["name"], pid))

    @safe
    def save_template(self):
        path, _ = QFileDialog.getSaveFileName(self, t("template_csv"), "stock_template.csv", "CSV (*.csv)")
        if path:
            with open(path, "w", newline="", encoding="utf-8-sig") as f:
                out = csv.writer(f)
                out.writerow(["product_id"] + FIELDS)
                out.writerow(["", "8901234", "Sample soap", "Care", "Lux", "B1", "", "100", "g", "24", "20",
                              "30", "28", "2027-12-31", "5", "Rahim Traders", "INV-1", ""])

    @safe
    def import_csv(self):
        """Adds many purchases from a CSV (same columns as the template). All rows are checked first."""
        path, _ = QFileDialog.getOpenFileName(self, t("import_csv"), "", "CSV (*.csv)")
        if not path:
            return
        with open(path, newline="", encoding="utf-8-sig") as f:
            rows = [{(k or "").strip().lower(): (v or "").strip() for k, v in r.items()}
                    for r in csv.DictReader(f)]
        if not rows:
            raise ValueError(t("imp_empty"))
        items, errors = [], []
        for n, r in enumerate(rows, start=2):  # row 1 is the header
            try:
                product, batch = self.parse_stock({k: r.get(k, "") for k in FIELDS})
                pid = r.get("product_id", "").upper()
                if pid and not db.find_product_exact(pid):
                    raise ValueError(t("e_pid", pid))
                items.append((product, batch, pid))
            except Exception as e:
                errors.append(t("imp_row", n, e))
        if errors:
            raise ValueError(t("imp_bad", "\n".join(errors[:10])))
        count, new = db.add_many(items)
        QMessageBox.information(self, t("saved"), t("imp_ok", count, new))

    def export_table(self, table, filename):
        """Saves what the table shows as a CSV file (admin only)."""
        if self.user["role"] != "admin":
            raise PermissionError("Only an administrator can export business data.")
        db.audit(None, "table_export_requested", f"file={filename}")
        path, _ = QFileDialog.getSaveFileName(self, t("export"), filename, "CSV (*.csv)")
        if not path:
            return
        heads = [table.horizontalHeaderItem(c).text() for c in range(table.columnCount())]
        with open(path, "w", newline="", encoding="utf-8-sig") as f:
            out = csv.writer(f)
            out.writerow(heads)
            for r in range(table.rowCount()):
                out.writerow([csv_value(table.item(r, c).text() if table.item(r, c) else "")
                              for c in range(table.columnCount())])

    # ---------- Current stock ----------
    def build_stock(self):
        self.sum_label = QLabel()
        self.sum_label.setStyleSheet("font-weight:700;")
        self.s_search = search_box()
        self.s_search.textChanged.connect(self.load_stock)
        self.stock_table = make_table([t(k) for k in ("pid", "barcode", "item", "category", "company", "weight",
                                                      "instock", "costval", "sellval", "status")])
        if self.user["role"] != "admin":
            self.stock_table.setColumnHidden(7, True)
            self.stock_table.setColumnHidden(8, True)
        for w in (self.sum_label, self.s_search):
            self.v.addWidget(w)
        self.v.addWidget(self.stock_table, 1)
        self.stock_export_button = button(t("export"), lambda: self.export_table(self.stock_table, "stock.csv"))
        self.stock_export_button.setVisible(self.user["role"] == "admin")
        self.v.addWidget(self.stock_export_button, alignment=Qt.AlignRight)

    @safe
    def load_stock(self):
        q = self.s_search.text().strip().lower()
        rows, cost, flagged = [], Decimal(0), 0
        for r in db.stock_summary():
            if q not in f"{r['name']} {r['product_id']} {r['barcode']} {r['category'] or ''} {r['company'] or ''}".lower():
                continue
            left = int(r["left_qty"])
            state = "out" if left == 0 else "low" if left < r["reorder"] else "ok"
            left_display = quantity_text(r, left)
            flagged += state != "ok"
            cost += r["cost_value"]
            rows.append((r["product_id"], (r["product_id"], r["barcode_raw"] or "", r["name"], r["category"] or "",
                                           r["company"] or "", wt(r), left_display, money(r["cost_value"]),
                                           money(r["sell_value"]), t(state)), state))
        fill(self.stock_table, rows)
        if self.user["role"] == "admin":
            self.sum_label.setText(t("sum_stock", len(rows), money(cost), flagged))
        else:
            self.sum_label.setText(f"Products: {len(rows)} | Items requiring attention: {flagged}")

    # ---------- Batches ----------
    def build_batches(self):
        self.b_search = search_box()
        self.b_search.textChanged.connect(self.load_batches)
        self.batch_table = make_table([t(k) for k in (
            "pid", "barcode", "item", "company", "batch", "serial", "bought_on", "seller", "invoice", "expiry",
            "bought", "left", "buy", "mrp", "price", "remarks")])
        self.batch_table.itemDoubleClicked.connect(self.set_price)
        self.v.addWidget(self.b_search)
        self.v.addWidget(self.batch_table, 1)
        row = QHBoxLayout()
        row.addStretch()
        row.addWidget(button(t("export"), lambda: self.export_table(self.batch_table, "batches.csv")))
        row.addWidget(button(t("setprice"), self.set_price, "gold"))
        self.v.addLayout(row)

    @safe
    def load_batches(self):
        self.batch_rows = {r["id"]: r for r in db.stock(self.b_search.text().strip())}
        fill(self.batch_table, [(i, (r["product_id"], r["barcode_raw"] or "", r["name"], r["company"] or "",
                                     r["batch_code"], r["serial_no"] or "", when(r["created"]),
                                     r["supplier"] or "", r["invoice_no"] or "", r["expiry"] or "",
                                     quantity_text(r, r["qty"]), quantity_text(r, r["qty_left"]),
                                     money(r["buy"]), money(r["mrp"]), money(r["sell"]),
                                     r["remarks"] or ""),
                                 "out" if r["qty_left"] == 0 else "low" if r["qty_left"] < r["reorder"] else "")
                                for i, r in self.batch_rows.items()])

    @safe
    def set_price(self):
        bid = picked(self.batch_table)
        if bid is None:
            return
        row = self.batch_rows[bid]
        basis = price_basis_text(row)
        prompt = t("askprice_basis", row["name"], basis) if basis else t("askprice", row["name"], money(row["mrp"]))
        text, ok = QInputDialog.getText(self, t("setprice"), prompt)
        if not ok:
            return
        price = num(text)
        if row.get("item_mode") not in ("loose_qty", "loose_weight") and price > row["mrp"]:
            raise ValueError(t("e_mrp"))
        db.execute("UPDATE batches SET sell=%s WHERE id=%s", (price, bid))
        db.audit(None, "batch_price_changed", f"batch_id={bid}")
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
        if self.user["role"] != "admin":
            self.trans_table.setColumnHidden(7, True)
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
        if self.user["role"] != "admin":
            want = "out"  # employee must not see purchase costs / margin history
        self.trans_rows = [r for r in db.transactions() if want in (None, r["kind"])]
        fill(self.trans_table, [(n, (when(r["created"]), t("in" if r["kind"] == "in" else "out_t"), r["ref"],
                                     r["name"], quantity_text(r, r["qty"]), money(r["price"]), money(r["amount"]),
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
        if self.user["role"] != "admin":
            raise PermissionError("Only an administrator can export transaction data.")
        db.audit(None, "transaction_export_requested", "")
        path, _ = QFileDialog.getSaveFileName(self, t("export"), "transactions.csv", "CSV (*.csv)")
        if self.trans_rows and path:
            with open(path, "w", newline="", encoding="utf-8-sig") as f:
                out = csv.DictWriter(f, fieldnames=self.trans_rows[0].keys())
                out.writeheader()
                out.writerows(self.trans_rows)


def _setup_logging():
    """Create a persistent log before any database or UI startup work."""
    APP_DATA.mkdir(parents=True, exist_ok=True)
    log_file = APP_DATA / "log.txt"
    handler = logging.FileHandler(log_file, encoding="utf-8")
    handler.setFormatter(logging.Formatter(
        "%(asctime)s | %(levelname)s | %(name)s | %(message)s"))
    root = logging.getLogger()
    root.setLevel(logging.INFO)
    # Avoid duplicate file handlers if main() is invoked more than once in tests.
    if not any(isinstance(h, logging.FileHandler) and
               Path(getattr(h, "baseFilename", "")).resolve() == log_file.resolve()
               for h in root.handlers):
        root.addHandler(handler)
    else:
        handler.close()
    logging.getLogger("Dokaan").info("Dokaan started; log file: %s", log_file)


def _exception_hook(exc_type, exc_value, exc_tb):
    logging.getLogger("Dokaan").critical("Uncaught application exception",
                                          exc_info=(exc_type, exc_value, exc_tb))
    sys.__excepthook__(exc_type, exc_value, exc_tb)



class _DbInitWorker(QThread):
    done = Signal()
    failed = Signal(object)

    def run(self):
        try:
            db.init()
            self.done.emit()
        except Exception as exc:
            self.failed.emit(exc)


class ModernSplashScreen(QWidget):
    """Low-CPU splash screen: static shadow, gradient, glow and logo are cached once."""

    def __init__(self, logo_path=None):
        super().__init__(None, Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.SplashScreen)
        self.setAttribute(Qt.WA_TranslucentBackground, True)
        self.setFixedSize(460, 390)

        self._logo = QPixmap(str(logo_path)) if logo_path and Path(logo_path).exists() else QPixmap()
        self._start_t = time.monotonic()
        self._angle = 0.0
        self._pulse = 0.0
        self._bar_pos = 0.0
        self._finishing = False
        self._status = "Starting Dokaan"
        self._fade_anim = None

        margin = 22
        self._card = QRectF(margin, margin, self.width() - margin * 2, self.height() - margin * 2)
        self._cx = self._card.center().x()
        self._cy = self._card.top() + 118
        self._ring = QRectF(self._cx - 66, self._cy - 66, 132, 132)
        self._inner_ring = self._ring.adjusted(8, 8, -8, -8)
        bar_w = self._card.width() - 96
        self._bar_rect = QRectF(self._cx - bar_w / 2, self._card.bottom() - 78, bar_w, 6)

        self._status_font = QFont()
        self._status_font.setPixelSize(13)
        self._status_font.setWeight(QFont.DemiBold)

        # Build the static background layer once so paintEvent only redraws moving arcs/pill/text.
        self._bg_cache = self._build_background_cache()

        self._timer = QTimer(self)
        self._timer.setInterval(33)  # ~30 FPS (roughly half the ticks of 60 FPS)
        self._timer.timeout.connect(self._tick)
        self._timer.start()

        screen = QApplication.primaryScreen()
        if screen is not None:
            self.move(screen.availableGeometry().center() - self.rect().center())
        self.setWindowOpacity(0.0)

    def _build_background_cache(self):
        dpr = self.devicePixelRatioF()
        pix = QPixmap(round(self.width() * dpr), round(self.height() * dpr))
        pix.setDevicePixelRatio(dpr)
        pix.fill(Qt.transparent)

        p = QPainter(pix)
        p.setRenderHint(QPainter.Antialiasing, True)
        p.setRenderHint(QPainter.SmoothPixmapTransform, True)

        card = self._card
        cx, cy = self._cx, self._cy

        # Soft layered drop shadow (drawn once)
        for i in range(10, 0, -1):
            alpha = int(18 * (1 - i / 11))
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(4, 24, 17, alpha))
            p.drawRoundedRect(card.adjusted(-i, -i + 4, i, i + 4), 22 + i * 0.4, 22 + i * 0.4)

        # Emerald gradient card surface
        bg = QLinearGradient(card.topLeft(), card.bottomRight())
        bg.setColorAt(0.0, QColor("#0b4a37"))
        bg.setColorAt(0.55, QColor("#0f5c43"))
        bg.setColorAt(1.0, QColor("#083627"))
        p.setBrush(bg)
        p.setPen(QPen(QColor(242, 176, 30, 110), 1.3))
        p.drawRoundedRect(card, 22, 22)

        # Soft warm radial glow behind logo badge (drawn once)
        glow_r = 98.0
        glow = QRadialGradient(QPointF(cx, cy), glow_r)
        glow.setColorAt(0.0, QColor(242, 176, 30, 56))
        glow.setColorAt(1.0, QColor(242, 176, 30, 0))
        p.setPen(Qt.NoPen)
        p.setBrush(glow)
        p.drawEllipse(QPointF(cx, cy), glow_r, glow_r)

        # Static track ring behind orbiting arc
        p.setBrush(Qt.NoBrush)
        p.setPen(QPen(QColor(255, 255, 255, 28), 3.0))
        p.drawEllipse(self._ring)

        # Circular logo badge + crisp icon
        badge = QRectF(cx - 50, cy - 50, 100, 100)
        p.setBrush(QColor("#0a4230"))
        p.setPen(QPen(QColor(255, 255, 255, 30), 1.0))
        p.drawEllipse(badge)

        if not self._logo.isNull():
            p.save()
            clip = QPainterPath()
            clip.addEllipse(badge.adjusted(4, 4, -4, -4))
            p.setClipPath(clip)
            scaled = self._logo.scaled(74, 74, Qt.KeepAspectRatio, Qt.SmoothTransformation)
            p.drawPixmap(int(cx - scaled.width() / 2), int(cy - scaled.height() / 2), scaled)
            p.restore()

        # Brand title, subtitle and developer credit (pixel sizes stay consistent across ZOOM settings)
        title_font = QFont()
        title_font.setPixelSize(32)
        title_font.setWeight(QFont.Bold)
        p.setFont(title_font)
        p.setPen(QColor("#ffffff"))
        p.drawText(QRectF(card.left(), cy + 74, card.width(), 38), Qt.AlignCenter, "Dokaan")

        sub_font = QFont()
        sub_font.setPixelSize(13)
        p.setFont(sub_font)
        p.setPen(QColor("#cfe3da"))
        p.drawText(QRectF(card.left(), cy + 112, card.width(), 22), Qt.AlignCenter, "Stock & Billing System")

        credit_font = QFont()
        credit_font.setPixelSize(11)
        p.setFont(credit_font)
        p.setPen(QColor(190, 214, 204, 165))
        p.drawText(QRectF(card.left(), card.bottom() - 34, card.width(), 20), Qt.AlignCenter, "Developed by Rudranil")

        # Empty progress bar track
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(7, 42, 31, 210))
        p.drawRoundedRect(self._bar_rect, 3, 3)

        p.end()
        return pix

    def _tick(self):
        t_now = time.monotonic() - self._start_t
        self._angle = (t_now * 210.0) % 360.0
        self._pulse = 0.5 + 0.5 * math.sin(t_now * 3.0)
        self._bar_pos = 0.5 + 0.5 * math.sin(t_now * 2.8 - math.pi / 2)

        if not self._finishing:
            dots = "." * (int(t_now * 2.5) % 4)
            if t_now < 1.2:
                base = "Starting Dokaan"
            elif t_now < 3.0:
                base = "Connecting to database"
            else:
                base = "Almost ready"
            self._status = f"{base}{dots}"
        self.update()

    def show_with_fade(self):
        self.show()
        self._fade_anim = QPropertyAnimation(self, b"windowOpacity", self)
        self._fade_anim.setDuration(220)
        self._fade_anim.setStartValue(0.0)
        self._fade_anim.setEndValue(1.0)
        self._fade_anim.setEasingCurve(QEasingCurve.OutCubic)
        self._fade_anim.start()

    def finish_and_close(self, on_done):
        if not self.isVisible():
            self._timer.stop()
            on_done()
            return
        self._finishing = True
        self._status = "Ready!"
        self.update()

        def _fade_out():
            if not self.isVisible():
                self._timer.stop()
                on_done()
                return
            if self._fade_anim is not None:
                self._fade_anim.stop()
            self._fade_anim = QPropertyAnimation(self, b"windowOpacity", self)
            self._fade_anim.setDuration(220)
            self._fade_anim.setStartValue(self.windowOpacity())
            self._fade_anim.setEndValue(0.0)
            self._fade_anim.setEasingCurve(QEasingCurve.InCubic)
            self._fade_anim.finished.connect(lambda: (self._timer.stop(), self.close(), on_done()))
            self._fade_anim.start()

        QTimer.singleShot(150, _fade_out)

    def closeEvent(self, event):
        self._timer.stop()
        if self._fade_anim is not None:
            self._fade_anim.stop()
        super().closeEvent(event)

    def paintEvent(self, _event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing, True)

        # Single blit for shadow, card gradient, glow, badge, logo, static text and bar track
        p.drawPixmap(0, 0, self._bg_cache)

        # Dynamic orbiting gold arc(s)
        p.setBrush(Qt.NoBrush)
        p.setPen(QPen(QColor("#f2b01e"), 3.8, Qt.SolidLine, Qt.RoundCap))
        span = 360.0 if self._finishing else (85.0 + 45.0 * self._pulse)
        p.drawArc(self._ring, int(-self._angle * 16), int(-span * 16))

        if not self._finishing:
            p.setPen(QPen(QColor(255, 224, 138, 95), 2.0, Qt.SolidLine, Qt.RoundCap))
            p.drawArc(self._inner_ring, int((self._angle * 1.45) * 16), int(55 * 16))

        # Dynamic progress bar fill / sliding pill
        bar = self._bar_rect
        p.setPen(Qt.NoPen)
        p.setBrush(QColor("#f2b01e"))
        if self._finishing:
            p.drawRoundedRect(bar, 3, 3)
        else:
            pill_w = bar.width() * 0.34
            pill_x = bar.left() + (bar.width() - pill_w) * self._bar_pos
            p.drawRoundedRect(QRectF(pill_x, bar.top(), pill_w, bar.height()), 3, 3)

        # Dynamic status text
        p.setFont(self._status_font)
        p.setPen(QColor("#f2b01e"))
        p.drawText(QRectF(self._card.left(), self._card.bottom() - 62, self._card.width(), 22),
                   Qt.AlignCenter, self._status)


def show_monthly_developer_credit(parent=None):
    """Show the developer credit page once per calendar month per installation."""
    month_key = date.today().strftime("%Y-%m")
    marker_file = APP_DATA / "monthly_credit.json"

    try:
        saved = json.loads(marker_file.read_text(encoding="utf-8")) if marker_file.exists() else {}
        if saved.get("shown_month") == month_key:
            return
    except (OSError, ValueError, TypeError):
        # A missing or damaged marker should not prevent the application opening.
        pass

    dialog = QDialog(parent)
    dialog.setWindowTitle("About Dokaan")
    dialog.setWindowIcon(QIcon(str(resource_path("assets/ShopTill.ico"))))
    dialog.setFixedWidth(470)
    dialog.setStyleSheet("""
        QDialog { background:#f4f7f5; }
        QFrame#creditCard { background:#ffffff; border:1px solid #d5e2db; border-radius:16px; }
        QLabel#creditBrand { color:#0f5c43; font-size:27px; font-weight:800; }
        QLabel#creditVersion { color:#63786e; font-size:13px; }
        QLabel#creditHeading { color:#183b2c; font-size:17px; font-weight:700; }
        QLabel#creditDeveloper { color:#0f5c43; font-size:20px; font-weight:800; }
        QLabel#creditEmail { color:#1769aa; font-size:14px; }
        QLabel#creditThanks { color:#63786e; font-size:12px; }
        QPushButton { background:#0f5c43; color:white; border:0; border-radius:8px;
                      padding:10px 28px; font-weight:700; min-width:100px; }
        QPushButton:hover { background:#0a4432; }
    """)

    outer = QVBoxLayout(dialog)
    outer.setContentsMargins(22, 22, 22, 22)
    card = QFrame()
    card.setObjectName("creditCard")
    layout = QVBoxLayout(card)
    layout.setContentsMargins(28, 26, 28, 24)
    layout.setSpacing(12)
    layout.setAlignment(Qt.AlignHCenter)

    logo_path = resource_path("assets/ShopTill.png")
    if logo_path.is_file():
        logo = QLabel()
        logo.setAlignment(Qt.AlignCenter)
        pixmap = QPixmap(str(logo_path))
        if not pixmap.isNull():
            logo.setPixmap(pixmap.scaled(92, 92, Qt.KeepAspectRatio, Qt.SmoothTransformation))
            layout.addWidget(logo)

    brand = QLabel("Dokaan")
    brand.setObjectName("creditBrand")
    brand.setAlignment(Qt.AlignCenter)
    layout.addWidget(brand)

    version = QLabel(f"Version {APP_VERSION}")
    version.setObjectName("creditVersion")
    version.setAlignment(Qt.AlignCenter)
    layout.addWidget(version)

    layout.addSpacing(8)
    heading = QLabel("Developed and maintained by")
    heading.setObjectName("creditHeading")
    heading.setAlignment(Qt.AlignCenter)
    layout.addWidget(heading)

    developer = QLabel(DEVELOPER_NAME)
    developer.setObjectName("creditDeveloper")
    developer.setAlignment(Qt.AlignCenter)
    layout.addWidget(developer)

    email = QLabel(DEVELOPER_EMAIL)
    email.setObjectName("creditEmail")
    email.setTextInteractionFlags(Qt.TextSelectableByMouse)
    email.setAlignment(Qt.AlignCenter)
    layout.addWidget(email)

    layout.addSpacing(8)
    thanks = QLabel("Thank you for using Dokaan.")
    thanks.setObjectName("creditThanks")
    thanks.setAlignment(Qt.AlignCenter)
    layout.addWidget(thanks)
    outer.addWidget(card)

    close_button = QPushButton("Continue")
    close_button.clicked.connect(dialog.accept)
    outer.addWidget(close_button, alignment=Qt.AlignCenter)

    dialog.exec()

    # Record the month after the page has been dismissed, so it appears once
    # per calendar month and does not interrupt every subsequent launch.
    try:
        marker_file.write_text(
            json.dumps({"shown_month": month_key}, ensure_ascii=False),
            encoding="utf-8",
        )
        if os.name != "nt":
            os.chmod(marker_file, 0o600)
    except OSError:
        logging.getLogger("Dokaan").exception("Could not save monthly developer credit date")


class _CloudReportingWorker(QThread):
    """Runs cloud uploads off the GUI thread; failures never block Dokaan."""
    def run(self):
        sales_summary.run_uploads(
            db, APP_DATA, CONFIG_FILE, APP_DATA / "log.txt"
        )


def main():
    _setup_logging()
    # Generate one persistent installation identifier even before cloud reporting is configured.
    try:
        sales_summary.ensure_app_id(APP_DATA)
    except Exception:
        logging.getLogger("Dokaan").exception("Could not initialize installation app_id")
    sys.excepthook = _exception_hook
    app = QApplication(sys.argv)
    app.setApplicationName("Dokaan")
    app.setOrganizationName("Dokaan")
    icon_path = resource_path("assets/ShopTill.ico")
    if icon_path.exists():
        app.setWindowIcon(QIcon(str(icon_path)))
    app.setStyle("Fusion")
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
        QFontDatabase.addApplicationFont(str(ttf))
    font = app.font()
    font.setPointSizeF(10 * ZOOM)
    app.setFont(font)
    app.setStyleSheet(QSS)
    splash = ModernSplashScreen(resource_path("assets/ShopTill.png"))
    try:
        started = time.monotonic()
        min_display_ms = 600  # set to 0 for instant transition on fast PCs
        loop = QEventLoop()
        state = {"error": None}
        worker = _DbInitWorker()

        def on_done():
            wait_ms = max(0, min_display_ms - int((time.monotonic() - started) * 1000))
            QTimer.singleShot(wait_ms, lambda: splash.finish_and_close(loop.quit))

        def on_failed(exc):
            state["error"] = exc
            loop.quit()

        worker.done.connect(on_done)
        worker.failed.connect(on_failed)
        splash.show_with_fade()
        worker.start()
        loop.exec()
        worker.wait()

        if state["error"] is not None:
            raise state["error"]

        splash.close()
        splash.deleteLater()
        splash = None

        user = auth.login()
        if not user:
            return
        db.CURRENT_USER_ID = user["user_id"]
        show_monthly_developer_credit()
    except Exception as error:
        if splash:
            splash.close()
        logging.getLogger("Dokaan").exception("Startup/login failure")
        QMessageBox.critical(None, t("dberr"), f"{error}\n\n{t('dbhelp')}\n\nSee log.txt for details.")
        return
    window = App(user)
    if icon_path.exists():
        window.setWindowIcon(QIcon(str(icon_path)))
    window.showMaximized()
    logging.getLogger("Dokaan").info("Main window opened for role=%s", user["role"])

    # Cloud reporting is optional and runs in the background. Retry every 6 hours.
    cloud_worker = {"thread": None}

    def start_cloud_reporting():
        thread = cloud_worker["thread"]
        if thread is not None and thread.isRunning():
            return
        worker = _CloudReportingWorker()
        cloud_worker["thread"] = worker  # retain the QThread object
        worker.start()

    cloud_retry_timer = QTimer()
    cloud_retry_timer.timeout.connect(start_cloud_reporting)
    cloud_retry_timer.start(6 * 60 * 60 * 1000)
    QTimer.singleShot(5000, start_cloud_reporting)

    app.exec()


if __name__ == "__main__":
    main()
