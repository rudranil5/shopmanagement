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

from PySide6.QtCore import (QEasingCurve, QEvent, QEventLoop, QPointF,
                            QPropertyAnimation, QRectF, QThread, Signal,
                            QVariantAnimation)
from PySide6.QtGui import (QConicalGradient, QLinearGradient, QPainter,
                           QPainterPath, QPen, QRadialGradient, QPageSize,
                           QPageLayout)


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



def _splash_check_path(progress, cx, cy, size):
    """Draw a smooth vector checkmark path for progress in [0, 1]."""
    t_val = max(0.0, min(1.0, float(progress)))
    p1 = QPointF(cx - size * 0.44, cy + size * 0.04)
    p2 = QPointF(cx - size * 0.12, cy + size * 0.36)
    p3 = QPointF(cx + size * 0.48, cy - size * 0.34)
    path = QPainterPath()
    if t_val <= 0.0:
        return path
    path.moveTo(p1)
    split = 0.38
    if t_val <= split:
        k = t_val / split
        path.lineTo(p1.x() + (p2.x() - p1.x()) * k, p1.y() + (p2.y() - p1.y()) * k)
    else:
        path.lineTo(p2)
        k = min(1.0, (t_val - split) / (1.0 - split))
        path.lineTo(p2.x() + (p3.x() - p2.x()) * k, p2.y() + (p3.y() - p2.y()) * k)
    return path


class _StartupWorker(QThread):
    """Runs DB init and preloads active users off the GUI thread."""
    stage = Signal(int, str, float)
    done = Signal(bool, object)
    failed = Signal(object)

    def run(self):
        try:
            self.stage.emit(0, "Initializing Dokaan", 0.24)
            db.init()
            self.stage.emit(1, "Loading user accounts", 0.68)
            first_run = not auth.has_users()
            users = []
            if not first_run:
                users = db.query(
                    "SELECT username, role FROM app_users WHERE is_active=1 ORDER BY username"
                )
            self.stage.emit(2, "Preparing login screen", 0.94)
            self.done.emit(first_run, users)
        except Exception as exc:
            self.failed.emit(exc)


class DokaanSplash(QWidget):
    """High-polish emerald-and-gold splash with cached static layer (~40 FPS during startup)."""

    def __init__(self, logo_path=None):
        super().__init__(None, Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.SplashScreen)
        self.setAttribute(Qt.WA_TranslucentBackground, True)
        self.setFixedSize(520, 430)

        self._logo = QPixmap(str(logo_path)) if logo_path and Path(logo_path).exists() else QPixmap()
        self._start_t = time.monotonic()
        self._angle = 0.0
        self._pulse = 0.0
        self._prog = 0.06
        self._target_prog = 0.24
        self._stage_idx = 0
        self._status = "Initializing Dokaan"
        self._finishing = False
        self._complete_t = 0.0
        self._ripple_t = 0.0
        self._base_pos = None
        self._stopped = False
        self._anims = []
        self._timers = []

        # Deterministic pre-seeded golden micro-particles orbiting the badge
        self._particles = tuple(
            (i * 0.6283, 62.0 + (i % 3) * 18.0, 1.5 + (i % 3) * 0.7,
             0.55 + (i % 4) * 0.16, 0.35 + (i % 2) * 0.28)
            for i in range(10)
        )

        margin = 26
        self._card = QRectF(margin, margin, self.width() - margin * 2, self.height() - margin * 2)
        self._cx = self._card.center().x()
        self._cy = self._card.top() + 124
        self._ring = QRectF(self._cx - 72, self._cy - 72, 144, 144)
        self._inner_ring = self._ring.adjusted(9, 9, -9, -9)
        self._dial_r = 82.0
        bar_w = self._card.width() - 108
        self._bar_rect = QRectF(self._cx - bar_w / 2.0, self._card.bottom() - 94, bar_w, 7)

        self._status_font = QFont()
        self._status_font.setPixelSize(13)
        self._status_font.setWeight(QFont.DemiBold)
        self._pct_font = QFont()
        self._pct_font.setPixelSize(11)
        self._pct_font.setWeight(QFont.Bold)
        self._step_font = QFont()
        self._step_font.setPixelSize(9)
        self._step_font.setWeight(QFont.Bold)

        # Static background cached once at device pixel ratio for crisp, low-CPU repaints.
        self._bg_cache = self._build_background_cache()

        self._timer = QTimer(self)
        self._timer.setInterval(25)  # ~40 FPS silky motion
        self._timer.timeout.connect(self._tick)
        self._timer.start()

        screen = QApplication.primaryScreen()
        if screen is not None:
            self._base_pos = screen.availableGeometry().center() - self.rect().center()
            self.move(self._base_pos)
        self.setWindowOpacity(0.0)

    def _schedule(self, delay_ms, fn):
        t = QTimer(self)
        t.setSingleShot(True)
        t.setInterval(delay_ms)
        t.timeout.connect(fn)
        self._timers.append(t)
        t.start()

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

        # Multi-layer ambient shadow
        for i in range(14, 0, -1):
            alpha = int(16 * (1.0 - i / 15.0))
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(2, 16, 11, alpha))
            p.drawRoundedRect(card.adjusted(-i, -i + 6, i, i + 6), 24 + i * 0.45, 24 + i * 0.45)

        card_path = QPainterPath()
        card_path.addRoundedRect(card, 24, 24)
        p.save()
        p.setClipPath(card_path)

        # Obsidian-emerald radial gradient card surface
        bg = QRadialGradient(QPointF(cx, cy - 30), card.width() * 0.92)
        bg.setColorAt(0.0, QColor("#116448"))
        bg.setColorAt(0.45, QColor("#083a29"))
        bg.setColorAt(1.0, QColor("#041c14"))
        p.fillRect(card, bg)

        # Faint micro blueprint grid
        p.setPen(QColor(255, 255, 255, 10))
        for gx in range(int(card.left()) + 16, int(card.right()), 24):
            for gy in range(int(card.top()) + 16, int(card.bottom()), 24):
                p.drawPoint(gx, gy)

        # Diagonal glass sheen across upper-left corner
        sheen = QLinearGradient(card.topLeft(), QPointF(card.center().x() + 60, card.center().y()))
        sheen.setColorAt(0.0, QColor(255, 255, 255, 20))
        sheen.setColorAt(0.55, QColor(255, 255, 255, 5))
        sheen.setColorAt(1.0, QColor(255, 255, 255, 0))
        p.fillRect(card, sheen)

        # Warm ambient gold halo behind emblem
        glow = QRadialGradient(QPointF(cx, cy), 118.0)
        glow.setColorAt(0.0, QColor(247, 190, 45, 62))
        glow.setColorAt(1.0, QColor(247, 190, 45, 0))
        p.setPen(Qt.NoPen)
        p.setBrush(glow)
        p.drawEllipse(QPointF(cx, cy), 118.0, 118.0)

        # Crisp top edge gold highlight strip
        top_g = QLinearGradient(card.left() + 40, card.top(), card.right() - 40, card.top())
        top_g.setColorAt(0.0, QColor(247, 190, 45, 0))
        top_g.setColorAt(0.5, QColor(247, 190, 45, 180))
        top_g.setColorAt(1.0, QColor(247, 190, 45, 0))
        p.setPen(QPen(top_g, 2.2))
        p.drawLine(QPointF(card.left() + 36, card.top() + 1.1), QPointF(card.right() - 36, card.top() + 1.1))

        # Static track ring behind orbiting arcs
        p.setBrush(Qt.NoBrush)
        p.setPen(QPen(QColor(255, 255, 255, 24), 2.4))
        p.drawEllipse(self._ring)

        # Circular dark badge housing ShopTill.png
        badge = QRectF(cx - 52, cy - 52, 104, 104)
        p.setBrush(QColor("#073123"))
        p.setPen(QPen(QColor(247, 190, 45, 165), 2.0))
        p.drawEllipse(badge)

        if not self._logo.isNull():
            p.save()
            clip = QPainterPath()
            clip.addEllipse(badge.adjusted(5, 5, -5, -5))
            p.setClipPath(clip)
            scaled = self._logo.scaled(72, 72, Qt.KeepAspectRatio, Qt.SmoothTransformation)
            p.drawPixmap(int(cx - scaled.width() / 2), int(cy - scaled.height() / 2), scaled)
            p.restore()

        # Brand title, uppercase subtitle, and developer credit
        title_font = QFont()
        title_font.setPixelSize(30)
        title_font.setWeight(QFont.Bold)
        p.setFont(title_font)
        p.setPen(QColor("#ffffff"))
        p.drawText(QRectF(card.left(), cy + 88, card.width(), 34), Qt.AlignCenter, "Dokaan")

        sub_font = QFont()
        sub_font.setPixelSize(10)
        sub_font.setWeight(QFont.Bold)
        sub_font.setLetterSpacing(QFont.AbsoluteSpacing, 2.2)
        p.setFont(sub_font)
        p.setPen(QColor("#f7be2d"))
        p.drawText(QRectF(card.left(), cy + 121, card.width(), 16), Qt.AlignCenter, "SMART STOCK & BILLING")

        credit_font = QFont()
        credit_font.setPixelSize(11)
        p.setFont(credit_font)
        p.setPen(QColor(198, 224, 212, 165))
        p.drawText(QRectF(card.left(), card.bottom() - 28, card.width(), 18), Qt.AlignCenter, "Developed by Rudranil")

        # Empty progress bar track
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(255, 255, 255, 28))
        p.drawRoundedRect(self._bar_rect, 3.5, 3.5)

        p.restore()
        # Subtle card border
        p.setBrush(Qt.NoBrush)
        p.setPen(QPen(QColor(247, 190, 45, 92), 1.2))
        p.drawRoundedRect(card.adjusted(0.6, 0.6, -0.6, -0.6), 24, 24)
        p.end()
        return pix

    def set_stage(self, idx, text, target_progress):
        self._stage_idx = max(0, min(3, int(idx)))
        self._status = str(text)
        self._target_prog = max(self._target_prog, min(1.0, float(target_progress)))
        self.update()

    def _tick(self):
        t_now = time.monotonic() - self._start_t
        self._angle = (t_now * 205.0) % 360.0
        self._pulse = 0.5 + 0.5 * math.sin(t_now * 3.1)
        # Smooth exponential easing toward current stage target
        self._prog += (self._target_prog - self._prog) * 0.14
        if self._target_prog - self._prog < 0.002:
            self._prog = self._target_prog
        self.update()

    def show_with_rise(self):
        self.show()
        fade = QPropertyAnimation(self, b"windowOpacity", self)
        fade.setDuration(280)
        fade.setStartValue(0.0)
        fade.setEndValue(1.0)
        fade.setEasingCurve(QEasingCurve.OutCubic)
        self._anims.append(fade)
        fade.start()

        if self._base_pos is not None:
            rise = QVariantAnimation(self)
            rise.setDuration(360)
            rise.setStartValue(22)
            rise.setEndValue(0)
            rise.setEasingCurve(QEasingCurve.OutCubic)
            bx, by = self._base_pos.x(), self._base_pos.y()
            rise.valueChanged.connect(lambda dy: self.move(bx, by + int(dy)))
            self._anims.append(rise)
            rise.start()

    def play_complete(self, on_ready):
        if self._stopped or not self.isVisible():
            self._timer.stop()
            on_ready()
            return
        self._finishing = True
        self._stage_idx = 3
        self._status = "Ready"
        self._target_prog = 1.0
        self._prog = 1.0
        self._complete_t = 0.0
        self._ripple_t = 0.0

        ck = QVariantAnimation(self)
        ck.setDuration(360)
        ck.setStartValue(0.0)
        ck.setEndValue(1.0)
        ck.setEasingCurve(QEasingCurve.OutCubic)
        ck.valueChanged.connect(lambda v: (setattr(self, "_complete_t", float(v)), self.update()))
        self._anims.append(ck)
        ck.start()

        rp = QVariantAnimation(self)
        rp.setDuration(480)
        rp.setStartValue(0.0)
        rp.setEndValue(1.0)
        rp.setEasingCurve(QEasingCurve.OutQuad)
        rp.valueChanged.connect(lambda v: (setattr(self, "_ripple_t", float(v)), self.update()))
        self._anims.append(rp)
        rp.start()

        self._schedule(420, lambda: None if self._stopped else on_ready())

    def morph_out(self):
        """Cross-fade and gently lift away as LoginDialog rises in."""
        if self._stopped or not self.isVisible():
            self._stop_all()
            self.close()
            self.deleteLater()
            return
        fade = QPropertyAnimation(self, b"windowOpacity", self)
        fade.setDuration(280)
        fade.setStartValue(self.windowOpacity())
        fade.setEndValue(0.0)
        fade.setEasingCurve(QEasingCurve.InCubic)
        self._anims.append(fade)

        if self._base_pos is not None:
            bx, by = self._base_pos.x(), self._base_pos.y()
            lift = QVariantAnimation(self)
            lift.setDuration(280)
            lift.setStartValue(0)
            lift.setEndValue(-16)
            lift.setEasingCurve(QEasingCurve.InCubic)
            lift.valueChanged.connect(lambda dy: self.move(bx, by + int(dy)))
            self._anims.append(lift)
            lift.start()

        fade.finished.connect(lambda: (self._stop_all(), self.close(), self.deleteLater()))
        fade.start()

    def _stop_all(self):
        self._stopped = True
        self._timer.stop()
        for t in list(self._timers):
            t.stop()
        self._timers.clear()
        for anim in list(self._anims):
            anim.stop()
        self._anims.clear()

    def closeEvent(self, event):
        self._stop_all()
        super().closeEvent(event)

    def paintEvent(self, _event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing, True)
        t_now = time.monotonic() - self._start_t
        cx, cy = self._cx, self._cy

        # Single blit of cached shadow, obsidian-emerald card, grid, halo, logo badge, text, and empty track
        p.drawPixmap(0, 0, self._bg_cache)

        # Clip dynamic elements to rounded card interior
        card_clip = QPainterPath()
        card_clip.addRoundedRect(self._card, 24, 24)
        p.setClipPath(card_clip)

        # Breathing halo behind the emblem badge
        halo_alpha = int(20 + 28 * self._pulse)
        halo_r = 76.0 + 10.0 * self._pulse
        halo = QRadialGradient(QPointF(cx, cy), halo_r)
        halo.setColorAt(0.0, QColor(247, 190, 45, halo_alpha))
        halo.setColorAt(1.0, QColor(247, 190, 45, 0))
        p.setPen(Qt.NoPen)
        p.setBrush(halo)
        p.drawEllipse(QPointF(cx, cy), halo_r, halo_r)

        # 36 rotating precision dial ticks outside the ring
        p.save()
        p.translate(cx, cy)
        p.rotate(self._angle * 0.14)
        for i in range(36):
            major = (i % 9 == 0)
            r_in = self._dial_r - (3.5 if major else 1.5)
            r_out = self._dial_r + (3.5 if major else 2.0)
            alpha = 135 if major else 42
            col = QColor(247, 190, 45, alpha) if major else QColor(255, 255, 255, alpha)
            p.setPen(QPen(col, 1.5 if major else 1.0, Qt.SolidLine, Qt.RoundCap))
            p.drawLine(QPointF(r_in, 0), QPointF(r_out, 0))
            p.rotate(10.0)
        p.restore()

        # Orbiting golden micro-particles
        p.setPen(Qt.NoPen)
        for p_angle, p_rad, p_size, p_speed, p_alpha in self._particles:
            ang = p_angle + t_now * p_speed
            px = cx + math.cos(ang) * p_rad
            py = cy + math.sin(ang) * p_rad
            twinkle = 0.55 + 0.45 * math.sin(t_now * 4.2 + p_angle * 3.0)
            p.setBrush(QColor(247, 190, 45, int(210 * p_alpha * twinkle)))
            p.drawEllipse(QPointF(px, py), p_size, p_size)

        if self._finishing:
            # Expanding completion ripple ring
            if self._ripple_t > 0.0:
                rr = 54.0 + 48.0 * self._ripple_t
                ra = int(190 * (1.0 - self._ripple_t))
                p.setBrush(Qt.NoBrush)
                p.setPen(QPen(QColor(247, 190, 45, ra), 2.5))
                p.drawEllipse(QPointF(cx, cy), rr, rr)

            # Full gold completion arc around badge
            p.setBrush(Qt.NoBrush)
            p.setPen(QPen(QColor("#f7be2d"), 4.2, Qt.SolidLine, Qt.RoundCap))
            p.drawArc(self._ring, 90 * 16, int(-360.0 * self._complete_t * 16))

            # Subtle emerald checkmark disc fading smoothly over logo badge
            disc_alpha = int(215 * min(1.0, self._complete_t * 1.4))
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(8, 56, 40, disc_alpha))
            p.drawEllipse(QPointF(cx, cy), 46.0, 46.0)
            p.setBrush(Qt.NoBrush)
            p.setPen(QPen(QColor("#f7be2d"), 5.0, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
            p.drawPath(_splash_check_path(self._complete_t, cx, cy, 42.0))
        else:
            # Periodic laser scan shimmer across logo badge
            scan_cycle = t_now % 2.8
            if scan_cycle < 1.0:
                st = scan_cycle / 1.0
                sy = (cy - 44.0) + st * 88.0
                sfade = math.sin(st * math.pi)
                badge_clip = QPainterPath()
                badge_clip.addEllipse(QRectF(cx - 46, cy - 46, 92, 92))
                p.save()
                p.setClipPath(badge_clip)
                slg = QLinearGradient(cx - 46, sy, cx + 46, sy)
                slg.setColorAt(0.0, QColor(247, 190, 45, 0))
                slg.setColorAt(0.5, QColor(255, 224, 125, int(165 * sfade)))
                slg.setColorAt(1.0, QColor(247, 190, 45, 0))
                p.setPen(QPen(QBrush(slg), 2.2))
                p.drawLine(QPointF(cx - 46, sy), QPointF(cx + 46, sy))
                p.restore()

            # Conical comet arc: head at -self._angle (moves CW); tail spans +145 deg CCW behind head
            comet = QConicalGradient(QPointF(cx, cy), -self._angle)
            comet.setColorAt(0.0, QColor(255, 224, 130, 255))
            comet.setColorAt(0.28, QColor(247, 190, 45, 135))
            comet.setColorAt(0.42, QColor(16, 185, 129, 0))
            comet.setColorAt(1.0, QColor(16, 185, 129, 0))
            p.setBrush(Qt.NoBrush)
            p.setPen(QPen(QBrush(comet), 4.0, Qt.SolidLine, Qt.RoundCap))
            p.drawArc(self._ring, int(-self._angle * 16), int(145 * 16))

            # Glowing orb tip locked to the head of the CW-moving comet arc
            rad = math.radians(self._angle)
            hx = cx + math.cos(rad) * 72.0
            hy = cy + math.sin(rad) * 72.0
            orb = QRadialGradient(QPointF(hx, hy), 9.0)
            orb.setColorAt(0.0, QColor(255, 240, 185, 245))
            orb.setColorAt(0.45, QColor(247, 190, 45, 125))
            orb.setColorAt(1.0, QColor(247, 190, 45, 0))
            p.setPen(Qt.NoPen)
            p.setBrush(orb)
            p.drawEllipse(QPointF(hx, hy), 9.0, 9.0)

            # Inner counter-rotating mint precision arc
            p.setBrush(Qt.NoBrush)
            p.setPen(QPen(QColor(52, 211, 153, 135), 2.0, Qt.SolidLine, Qt.RoundCap))
            p.drawArc(self._inner_ring, int((self._angle * 1.45) * 16), int(62 * 16))

        # Progress bar gradient fill + specular shimmer sweep
        bar = self._bar_rect
        fill_w = bar.width() * max(0.0, min(1.0, self._prog))
        if fill_w > 1.0:
            fill_r = QRectF(bar.left(), bar.top(), fill_w, bar.height())
            fg = QLinearGradient(bar.left(), 0, bar.right(), 0)
            fg.setColorAt(0.0, QColor("#10b981"))
            fg.setColorAt(0.65, QColor("#4ade80"))
            fg.setColorAt(1.0, QColor("#f7be2d"))
            p.setPen(Qt.NoPen)
            p.setBrush(fg)
            p.drawRoundedRect(fill_r, 3.5, 3.5)

            if not self._finishing:
                bar_clip = QPainterPath()
                bar_clip.addRoundedRect(fill_r, 3.5, 3.5)
                p.save()
                p.setClipPath(bar_clip)
                sw = (t_now * 1.35) % 1.4 - 0.2
                sx = bar.left() + fill_w * sw
                sg = QLinearGradient(sx - 36, 0, sx + 36, 0)
                sg.setColorAt(0.0, QColor(255, 255, 255, 0))
                sg.setColorAt(0.5, QColor(255, 255, 255, 130))
                sg.setColorAt(1.0, QColor(255, 255, 255, 0))
                p.fillRect(fill_r, sg)
                p.restore()

        # Status text (left) & live percentage (right)
        dots = "" if self._finishing else ("." * (int(t_now * 2.8) % 4))
        p.setFont(self._status_font)
        p.setPen(QColor("#e8f5ee") if not self._finishing else QColor("#fde08d"))
        p.drawText(QRectF(bar.left(), bar.bottom() + 6, bar.width() - 56, 20),
                   Qt.AlignLeft | Qt.AlignVCenter, f"{self._status}{dots}")

        pct_val = int(round(self._prog * 100))
        p.setFont(self._pct_font)
        p.setPen(QColor("#f7be2d"))
        p.drawText(QRectF(bar.right() - 56, bar.bottom() + 6, 56, 20),
                   Qt.AlignRight | Qt.AlignVCenter, f"{pct_val}%")

        # 4-step stage stepper pills (DB -> Accounts -> Login -> Ready)
        steps = ("DB", "ACCOUNTS", "LOGIN", "READY")
        step_y = bar.bottom() + 36
        gap = (bar.width() - 40.0) / (len(steps) - 1)
        x0 = bar.left() + 20.0
        for i in range(len(steps) - 1):
            done_seg = i < self._stage_idx
            p.setPen(QPen(QColor("#f7be2d") if done_seg else QColor(255, 255, 255, 38), 1.6))
            p.drawLine(QPointF(x0 + i * gap + 6, step_y), QPointF(x0 + (i + 1) * gap - 6, step_y))
        p.setFont(self._step_font)
        for i, lbl in enumerate(steps):
            sx = x0 + i * gap
            active = i == self._stage_idx
            done = i < self._stage_idx
            if active:
                p.setPen(Qt.NoPen)
                p.setBrush(QColor(247, 190, 45, 70))
                p.drawEllipse(QPointF(sx, step_y), 7.5, 7.5)
                p.setBrush(QColor("#f7be2d"))
                p.drawEllipse(QPointF(sx, step_y), 4.0, 4.0)
            elif done:
                p.setPen(Qt.NoPen)
                p.setBrush(QColor("#10b981"))
                p.drawEllipse(QPointF(sx, step_y), 4.0, 4.0)
            else:
                p.setPen(QPen(QColor(255, 255, 255, 70), 1.2))
                p.setBrush(QColor("#073123"))
                p.drawEllipse(QPointF(sx, step_y), 3.6, 3.6)
            p.setPen(QColor("#fde08d") if active else (QColor("#a7f3d0") if done else QColor(198, 224, 212, 115)))
            p.drawText(QRectF(sx - 30, step_y + 8, 60, 12), Qt.AlignCenter, lbl)

        p.end()


class _WorkspaceRevealOverlay(QWidget):
    """Gold-rimmed circular iris reveal unveiling the live maximized Dokaan workspace."""

    def __init__(self, parent_window, user, logo_path=None):
        super().__init__(parent_window)
        self._win = parent_window
        self._user = user or {}
        self._logo = QPixmap(str(logo_path)) if logo_path and Path(logo_path).exists() else QPixmap()
        self._progress = 0.0
        self._cleaned = False
        self._anim = None
        self.setAttribute(Qt.WA_TransparentForMouseEvents, False)
        self.setGeometry(parent_window.rect())
        parent_window.installEventFilter(self)
        self.raise_()
        self.show()

    def eventFilter(self, obj, event):
        if obj is self._win and event.type() == QEvent.Resize and not self._cleaned:
            self.setGeometry(self._win.rect())
        return super().eventFilter(obj, event)

    def start_reveal(self):
        self.setGeometry(self._win.rect())
        self.raise_()
        self.show()
        self._anim = QVariantAnimation(self)
        self._anim.setDuration(580)
        self._anim.setStartValue(0.0)
        self._anim.setEndValue(1.0)
        self._anim.setEasingCurve(QEasingCurve.InOutCubic)
        self._anim.valueChanged.connect(lambda v: (setattr(self, "_progress", float(v)), self.update()))
        self._anim.finished.connect(self._cleanup)
        self._anim.start()

    def _cleanup(self):
        if self._cleaned:
            return
        self._cleaned = True
        try:
            self._win.removeEventFilter(self)
        except RuntimeError:
            pass
        self.hide()
        self.deleteLater()

    def paintEvent(self, _event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing, True)
        p.setRenderHint(QPainter.SmoothPixmapTransform, True)
        w, h = float(self.width()), float(self.height())
        cx, cy = w / 2.0, h / 2.0
        max_r = math.hypot(cx, cy) + 48.0
        t_val = max(0.0, min(1.0, self._progress))
        hole_r = max_r * t_val

        # OddEvenFill mask cuts a growing circular aperture revealing the live App underneath
        mask = QPainterPath()
        mask.setFillRule(Qt.OddEvenFill)
        mask.addRect(QRectF(0, 0, w, h))
        if hole_r > 0.5:
            mask.addEllipse(QPointF(cx, cy), hole_r, hole_r)

        p.save()
        p.setClipPath(mask)
        bg = QLinearGradient(0, 0, w, h)
        bg.setColorAt(0.0, QColor("#0d573e"))
        bg.setColorAt(0.5, QColor("#073425"))
        bg.setColorAt(1.0, QColor("#041b13"))
        p.fillRect(self.rect(), bg)

        # Subtle logo emblem and greeting fading out as aperture expands
        emblem_alpha = max(0.0, 1.0 - t_val * 2.4)
        if emblem_alpha > 0.01:
            p.setOpacity(emblem_alpha)
            scale = 1.0 + t_val * 0.28
            badge_r = 46.0 * scale
            p.setBrush(QColor("#073123"))
            p.setPen(QPen(QColor("#f7be2d"), 2.4))
            p.drawEllipse(QPointF(cx, cy - 22), badge_r, badge_r)
            if not self._logo.isNull():
                clip_b = QPainterPath()
                clip_b.addEllipse(QPointF(cx, cy - 22), badge_r - 4, badge_r - 4)
                p.save()
                p.setClipPath(clip_b)
                lsize = int(64 * scale)
                scaled = self._logo.scaled(lsize, lsize, Qt.KeepAspectRatio, Qt.SmoothTransformation)
                p.drawPixmap(int(cx - scaled.width() / 2), int((cy - 22) - scaled.height() / 2), scaled)
                p.restore()
            uname = self._user.get("username", "")
            greet = f"স্বাগতম, {uname}" if strings.LANG == 1 else f"Welcome, {uname}"
            f = QFont()
            f.setPixelSize(26)
            f.setWeight(QFont.Bold)
            p.setFont(f)
            p.setPen(QColor("#ffffff"))
            p.drawText(QRectF(40, cy + 44, w - 80, 36), Qt.AlignCenter, greet)
            p.setOpacity(1.0)
        p.restore()

        # Glowing gold iris rim tracing the expanding reveal edge
        if 1.0 < hole_r < max_r:
            rim_alpha = int(235 * (1.0 - t_val * 0.65))
            p.setBrush(Qt.NoBrush)
            p.setPen(QPen(QColor(247, 190, 45, int(rim_alpha * 0.35)), 10.0))
            p.drawEllipse(QPointF(cx, cy), hole_r, hole_r)
            p.setPen(QPen(QColor(247, 190, 45, rim_alpha), 3.0))
            p.drawEllipse(QPointF(cx, cy), hole_r, hole_r)

        p.end()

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

    logo_path = resource_path("assets/ShopTill.png")
    splash_ref = {"obj": DokaanSplash(logo_path)}
    window_holder = {"window": None, "error": None}

    try:
        started = time.monotonic()
        min_display_ms = 650  # brief floor so the startup animation stays smooth on fast DBs
        loop = QEventLoop()
        state = {"error": None, "first_run": False, "users": []}
        worker = _StartupWorker()

        def on_stage(idx, text, target):
            sp = splash_ref["obj"]
            if sp is not None:
                sp.set_stage(idx, text, target)

        def on_done(first_run, users):
            state["first_run"] = first_run
            state["users"] = users
            wait_ms = max(0, min_display_ms - int((time.monotonic() - started) * 1000))

            def _complete():
                sp = splash_ref["obj"]
                if sp is not None:
                    sp.play_complete(loop.quit)
                else:
                    loop.quit()

            QTimer.singleShot(wait_ms, _complete)

        def on_failed(exc):
            state["error"] = exc
            loop.quit()

        worker.stage.connect(on_stage)
        worker.done.connect(on_done)
        worker.failed.connect(on_failed)
        splash_ref["obj"].show_with_rise()
        worker.start()
        loop.exec()
        worker.wait()

        if state["error"] is not None:
            raise state["error"]

        def _handoff_from_splash(dialog):
            # Overlapping morph: LoginDialog rises in while splash gently lifts & fades out.
            dialog.play_card_rise()
            sp = splash_ref["obj"]
            splash_ref["obj"] = None
            if sp is not None:
                QTimer.singleShot(80, sp.morph_out)

        def _handoff_to_app(authenticated_user, _dialog):
            # Construct & maximize App behind the iris reveal overlay before LoginDialog closes.
            try:
                db.CURRENT_USER_ID = authenticated_user["user_id"]
                win = App(authenticated_user)
                if icon_path.exists():
                    win.setWindowIcon(QIcon(str(icon_path)))
                reveal = _WorkspaceRevealOverlay(win, authenticated_user, logo_path)
                win._reveal_overlay = reveal
                win.showMaximized()
                window_holder["window"] = win
                logging.getLogger("Dokaan").info("Main window opened for role=%s", authenticated_user["role"])
                QTimer.singleShot(25, reveal.start_reveal)
            except Exception as handoff_exc:
                window_holder["error"] = handoff_exc

        user = auth.login(
            preloaded_users=state["users"],
            first_run=state["first_run"],
            on_splash_handoff=_handoff_from_splash,
            on_authenticated=_handoff_to_app,
        )

        # Clean up splash if login dialog never fired the handoff callback
        sp = splash_ref["obj"]
        if sp is not None:
            sp.close()
            sp.deleteLater()
            splash_ref["obj"] = None

        if not user:
            return

        if window_holder["error"] is not None:
            raise window_holder["error"]

        # Fallback if a custom auth flow returned without calling on_authenticated
        if window_holder["window"] is None:
            db.CURRENT_USER_ID = user["user_id"]
            win = App(user)
            if icon_path.exists():
                win.setWindowIcon(QIcon(str(icon_path)))
            win.showMaximized()
            window_holder["window"] = win
            logging.getLogger("Dokaan").info("Main window opened for role=%s", user["role"])

    except Exception as error:
        sp = splash_ref["obj"]
        if sp is not None:
            sp.close()
            sp.deleteLater()
            splash_ref["obj"] = None
        logging.getLogger("Dokaan").exception("Startup/login failure")
        QMessageBox.critical(None, t("dberr"), f"{error}\n\n{t('dbhelp')}\n\nSee log.txt for details.")
        return

    # Show the once-per-month developer credit cleanly over the revealed main window.
    def _maybe_show_credit():
        win = window_holder["window"]
        if win is not None and win.isVisible():
            show_monthly_developer_credit(win)

    QTimer.singleShot(850, _maybe_show_credit)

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
