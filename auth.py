"""ShopTill local authentication, user administration and manual DB recovery."""
import configparser
import hashlib
import hmac
import os
import secrets
import shutil
import subprocess
import tempfile
import sys
from pathlib import Path

from cryptography.fernet import Fernet, InvalidToken
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.kdf.pbkdf2 import PBKDF2HMAC
import base64

from PySide6.QtCore import Qt, QSize
from PySide6.QtGui import QIcon, QMovie, QPixmap
from PySide6.QtWidgets import (QDialog, QDialogButtonBox, QFormLayout, QHBoxLayout, QInputDialog,
    QLabel, QLineEdit, QMessageBox, QPushButton, QTableWidget, QTableWidgetItem, QComboBox, QFrame,
    QVBoxLayout, QWidget, QFileDialog)

import ctypes
from PySide6.QtCore import (QEasingCurve, QPointF, QPropertyAnimation, QRectF,
                            QThread, QVariantAnimation, Signal)
from PySide6.QtGui import QColor, QLinearGradient, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QButtonGroup, QGraphicsDropShadowEffect, QGridLayout

import db
import strings

ITERATIONS = 600_000


def _resource_path(relative_path):
    """Resolve bundled assets in both source runs and PyInstaller builds."""
    if getattr(sys, "frozen", False) and hasattr(sys, "_MEIPASS"):
        base_path = Path(sys._MEIPASS)
    else:
        base_path = Path(__file__).resolve().parent
    return base_path / relative_path


def _password_hash(password, salt=None):
    salt = salt or secrets.token_bytes(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, ITERATIONS)
    return salt.hex(), digest.hex()


def has_users():
    return bool(db.query("SELECT user_id FROM app_users LIMIT 1"))


def create_user(username, password, role="employee", created_by=None):
    username = username.strip()
    if not 3 <= len(username) <= 64 or not username.replace("_", "").replace(".", "").isalnum():
        raise ValueError("Username must be 3–64 characters and use letters, numbers, . or _.")
    if role not in ("admin", "employee"):
        raise ValueError("Invalid role.")
    salt, digest = _password_hash(password)
    db.execute("INSERT INTO app_users(username,password_salt,password_hash,role,is_active) VALUES(%s,%s,%s,%s,1)",
               (username, salt, digest, role))
    db.audit(created_by, "user_created", f"username={username}; role={role}")


def authenticate(username, password):
    rows = db.query("SELECT user_id,username,password_salt,password_hash,role,is_active FROM app_users WHERE username=%s LIMIT 1",
                    (username.strip(),))
    if not rows or not rows[0]["is_active"]:
        db.audit(None, "login_failed", f"username={username.strip()[:64]}")
        return None
    user = rows[0]
    _, candidate = _password_hash(password, bytes.fromhex(user["password_salt"]))
    if not hmac.compare_digest(candidate, user["password_hash"]):
        db.audit(None, "login_failed", f"username={username.strip()[:64]}")
        return None
    db.audit(user["user_id"], "login_success", "")
    return {"user_id": user["user_id"], "username": user["username"], "role": user["role"]}


def _caps_lock_on():
    """Return True if Caps Lock is active on Windows; False elsewhere."""
    if os.name == "nt":
        try:
            return bool(ctypes.windll.user32.GetKeyState(0x14) & 1)
        except Exception:
            return False
    return False


def _eye_icon(revealed=False):
    """Draw a crisp show/hide password icon in memory (no extra asset files)."""
    pix = QPixmap(22, 22)
    pix.fill(Qt.transparent)
    p = QPainter(pix)
    p.setRenderHint(QPainter.Antialiasing, True)
    p.setPen(QPen(QColor("#4f665b"), 1.7, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
    path = QPainterPath()
    path.moveTo(2.5, 11)
    path.quadTo(11, 3.2, 19.5, 11)
    path.quadTo(11, 18.8, 2.5, 11)
    p.drawPath(path)
    p.setBrush(QColor("#4f665b"))
    p.drawEllipse(QPointF(11, 11), 2.5, 2.5)
    if revealed:
        p.setPen(QPen(QColor("#0f5c43"), 2.0, Qt.SolidLine, Qt.RoundCap))
        p.drawLine(4, 18, 18, 4)
    p.end()
    return QIcon(pix)


class _AuthWorker(QThread):
    succeeded = Signal(object)
    failed = Signal(str)

    def __init__(self, first_run, username, password):
        super().__init__()
        self.first_run = first_run
        self.username = username
        self.password = password

    def run(self):
        try:
            if self.first_run:
                create_user(self.username, self.password, "admin")
                user = authenticate(self.username, self.password)
                if not user:
                    raise ValueError("Account created, but automatic sign-in failed.")
            else:
                user = authenticate(self.username, self.password)
                if not user:
                    raise ValueError(
                        "Incorrect password, or this account is disabled."
                        if strings.LANG == 0
                        else "পাসওয়ার্ড ভুল, অথবা এই অ্যাকাউন্টটি বন্ধ আছে।"
                    )
            self.succeeded.emit(user)
        except Exception as exc:
            import logging
            logging.getLogger("ShopTill").exception("Login/account setup failed")
            self.failed.emit(str(exc))


class _BrandPanel(QFrame):
    """Static emerald-gradient brand panel (0% idle CPU)."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("brandPanel")

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing, True)
        grad = QLinearGradient(0, 0, self.width(), self.height())
        grad.setColorAt(0.0, QColor("#0d533c"))
        grad.setColorAt(0.55, QColor("#0f5c43"))
        grad.setColorAt(1.0, QColor("#073325"))
        rect = QRectF(1, 1, self.width() - 1, self.height() - 2)
        path = QPainterPath()
        path.addRoundedRect(rect, 17, 17)
        p.setClipPath(path)
        p.fillRect(rect, grad)
        p.setClipping(False)
        p.fillRect(QRectF(self.width() - 24, 1, 24, self.height() - 2), grad)
        # Subtle static corner rings
        p.setClipPath(path)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(255, 255, 255, 11))
        p.drawEllipse(QPointF(-30, 55), 140, 140)
        p.setBrush(QColor(242, 176, 30, 18))
        p.drawEllipse(QPointF(self.width() + 20, self.height() - 35), 130, 130)
        p.end()
        super().paintEvent(event)


class LoginDialog(QDialog):
    def __init__(self, first_run=False, parent=None):
        super().__init__(parent)
        self.first_run = first_run
        self.user = None
        self._busy = False
        self._worker = None
        self._pw_visible = False
        self._shown_once = False
        self._anims = []
        self._active_users = []
        self._selected_username = None
        self._use_chips = False
        self._chip_group = None

        icon_path = _resource_path("assets/ShopTill.ico")
        if icon_path.is_file():
            self.setWindowIcon(QIcon(str(icon_path)))
        self.setMinimumSize(940, 600)

        self.setStyleSheet("""
            QDialog { background:#e6eeea; }
            QFrame#loginCard { background:#ffffff; border-radius:18px; border:1px solid #d5e2db; }
            QFrame#brandPanel { background:transparent; border:0; }
            QLabel#brandTitle { color:#ffffff; font-size:32px; font-weight:800; }
            QLabel#brandTag { color:#d8ebe1; font-size:14px; }
            QLabel#brandBullet { color:#eef7f2; font-size:13px; }
            QLabel#brandCredit { color:#f2b01e; font-size:12px; font-weight:600; }
            QLabel#formTitle { color:#103326; font-size:26px; font-weight:800; }
            QLabel#muted { color:#5d7469; font-size:13px; }
            QLabel#fieldLabel { color:#193d2e; font-size:13px; font-weight:600; }
            QLabel#warnLabel { color:#b45309; font-size:12px; }
            QLabel#capsLabel { color:#9a3412; font-size:12px; font-weight:600; }
            QLabel#errorBanner {
                background:#fef2f2; color:#991b1b; border:1px solid #fecaca;
                border-radius:8px; padding:8px 12px; font-size:13px;
            }
            QLineEdit, QComboBox {
                color:#142d22; background:#f9fbfa; border:1px solid #b5cabf;
                border-radius:9px; padding:9px 12px; min-height:22px; font-size:14px;
            }
            QLineEdit:focus, QComboBox:focus {
                background:#ffffff; border:2px solid #0f5c43; padding:8px 11px;
            }
            QComboBox QAbstractItemView {
                color:#142d22; background:#ffffff; selection-background-color:#d9eee3;
                selection-color:#10291d; outline:0; padding:4px;
            }
            QPushButton#userChip {
                background:#f1f6f3; color:#183b2c; border:1px solid #c3d5cb;
                border-radius:9px; padding:8px 12px; font-size:13px; font-weight:600;
                text-align:left;
            }
            QPushButton#userChip:hover { background:#e2efe8; border-color:#0f5c43; }
            QPushButton#userChip:checked {
                background:#0f5c43; color:#ffffff; border:1px solid #0f5c43;
            }
            QPushButton#primaryBtn {
                background:#0f5c43; color:#ffffff; border:0; border-radius:9px;
                padding:11px 20px; font-size:14px; font-weight:700; min-height:22px;
            }
            QPushButton#primaryBtn:hover { background:#0a4432; }
            QPushButton#primaryBtn:disabled { background:#98aba1; }
            QPushButton#langBtn {
                background:#edf4f0; color:#0f5c43; border:1px solid #c2d6cb;
                border-radius:14px; padding:5px 12px; font-size:12px; font-weight:700;
            }
            QPushButton#langBtn:hover { background:#dcebe3; }
            QPushButton#exitBtn {
                background:transparent; color:#5a7066; border:0;
                padding:6px 12px; font-size:13px; font-weight:600;
            }
            QPushButton#exitBtn:hover { color:#10261e; text-decoration:underline; }
        """)

        if not first_run:
            try:
                self._active_users = db.query(
                    "SELECT username, role FROM app_users WHERE is_active=1 ORDER BY username"
                )
            except Exception:
                self._active_users = []

        self._outer = QVBoxLayout(self)
        self._outer.setContentsMargins(28, 24, 28, 24)
        self._outer.addStretch(1)

        self._center_row = QHBoxLayout()
        self._center_row.addStretch(1)

        self.card = QFrame()
        self.card.setObjectName("loginCard")
        self.card.setFixedWidth(880)
        self.card.setMinimumHeight(540)
        shadow = QGraphicsDropShadowEffect(self.card)
        shadow.setBlurRadius(32)
        shadow.setOffset(0, 10)
        shadow.setColor(QColor(8, 42, 30, 48))
        self.card.setGraphicsEffect(shadow)

        card_lay = QHBoxLayout(self.card)
        card_lay.setContentsMargins(0, 0, 0, 0)
        card_lay.setSpacing(0)

        # ---- Left brand panel ----
        brand = _BrandPanel()
        brand.setFixedWidth(340)
        brand_lay = QVBoxLayout(brand)
        brand_lay.setContentsMargins(36, 40, 36, 36)
        brand_lay.addStretch(1)

        logo_lbl = QLabel()
        logo_lbl.setAlignment(Qt.AlignCenter)
        logo_pix = QPixmap(str(_resource_path("assets/ShopTill.png")))
        if not logo_pix.isNull():
            badge = QPixmap(116, 116)
            badge.fill(Qt.transparent)
            bp = QPainter(badge)
            bp.setRenderHint(QPainter.Antialiasing, True)
            bp.setRenderHint(QPainter.SmoothPixmapTransform, True)
            bp.setBrush(QColor("#0a4230"))
            bp.setPen(QPen(QColor(242, 176, 30, 165), 2.5))
            bp.drawEllipse(QRectF(4, 4, 108, 108))
            clip = QPainterPath()
            clip.addEllipse(QRectF(9, 9, 98, 98))
            bp.setClipPath(clip)
            scaled = logo_pix.scaled(78, 78, Qt.KeepAspectRatio, Qt.SmoothTransformation)
            bp.drawPixmap(int(58 - scaled.width() / 2), int(58 - scaled.height() / 2), scaled)
            bp.end()
            logo_lbl.setPixmap(badge)
        brand_lay.addWidget(logo_lbl)
        brand_lay.addSpacing(14)

        self._brand_title = QLabel("ShopTill")
        self._brand_title.setObjectName("brandTitle")
        self._brand_title.setAlignment(Qt.AlignCenter)
        brand_lay.addWidget(self._brand_title)

        self._brand_tag = QLabel()
        self._brand_tag.setObjectName("brandTag")
        self._brand_tag.setAlignment(Qt.AlignCenter)
        self._brand_tag.setWordWrap(True)
        brand_lay.addWidget(self._brand_tag)

        brand_lay.addSpacing(26)
        self._bullets = []
        for _ in range(3):
            b = QLabel()
            b.setObjectName("brandBullet")
            b.setWordWrap(True)
            brand_lay.addWidget(b)
            brand_lay.addSpacing(6)
            self._bullets.append(b)

        brand_lay.addStretch(1)
        self._brand_credit = QLabel()
        self._brand_credit.setObjectName("brandCredit")
        self._brand_credit.setAlignment(Qt.AlignCenter)
        brand_lay.addWidget(self._brand_credit)
        card_lay.addWidget(brand)

        # ---- Right form panel ----
        self._right = QWidget()
        self._right_lay = QVBoxLayout(self._right)
        self._right_lay.setContentsMargins(46, 26, 46, 28)
        self._right_lay.setSpacing(6)

        top_bar = QHBoxLayout()
        top_bar.addStretch(1)
        self._lang_btn = QPushButton()
        self._lang_btn.setObjectName("langBtn")
        self._lang_btn.setAutoDefault(False)
        self._lang_btn.setDefault(False)
        self._lang_btn.setCursor(Qt.PointingHandCursor)
        self._lang_btn.clicked.connect(self._toggle_language)
        top_bar.addWidget(self._lang_btn)
        self._right_lay.addLayout(top_bar)

        self._right_lay.addStretch(1)

        self._heading = QLabel()
        self._heading.setObjectName("formTitle")
        self._right_lay.addWidget(self._heading)

        self._subtitle = QLabel()
        self._subtitle.setObjectName("muted")
        self._subtitle.setWordWrap(True)
        self._right_lay.addWidget(self._subtitle)
        self._right_lay.addSpacing(8)

        self._user_lbl = QLabel()
        self._user_lbl.setObjectName("fieldLabel")
        self._right_lay.addWidget(self._user_lbl)

        if first_run:
            self.username = QLineEdit()
            self.username.setMaxLength(64)
            self.username.textChanged.connect(self.check_username)
            self.username.textChanged.connect(lambda _t: self._clear_error())
            self._right_lay.addWidget(self.username)
        elif 1 <= len(self._active_users) <= 6:
            self._use_chips = True
            self._chip_group = QButtonGroup(self)
            self._chip_group.setExclusive(True)
            chip_grid_widget = QWidget()
            chip_grid = QGridLayout(chip_grid_widget)
            chip_grid.setContentsMargins(0, 0, 0, 2)
            chip_grid.setHorizontalSpacing(8)
            chip_grid.setVerticalSpacing(8)
            for idx, row in enumerate(self._active_users):
                uname = row["username"]
                btn = QPushButton()
                btn.setObjectName("userChip")
                btn.setCheckable(True)
                btn.setAutoDefault(False)
                btn.setDefault(False)
                btn.setCursor(Qt.PointingHandCursor)
                btn.setProperty("username", uname)
                btn.setProperty("role", row["role"])
                btn.clicked.connect(lambda _c=False, u=uname: self._select_chip(u))
                self._chip_group.addButton(btn)
                if len(self._active_users) == 1:
                    chip_grid.addWidget(btn, 0, 0, 1, 2)
                    btn.setChecked(True)
                    self._selected_username = uname
                else:
                    chip_grid.addWidget(btn, idx // 2, idx % 2)
            self.username = chip_grid_widget
            self._right_lay.addWidget(chip_grid_widget)
        else:
            self.username = QComboBox()
            self.username.setEditable(False)
            self.username.addItem("", None)
            for row in self._active_users:
                self.username.addItem(row["username"], row["username"])
            self.username.setCurrentIndex(0)
            self.username.currentIndexChanged.connect(self._combo_changed)
            self._right_lay.addWidget(self.username)

        self._user_warn = QLabel("")
        self._user_warn.setObjectName("warnLabel")
        self._user_warn.setWordWrap(True)
        self._user_warn.hide()
        self._right_lay.addWidget(self._user_warn)

        self._pw_lbl = QLabel()
        self._pw_lbl.setObjectName("fieldLabel")
        self._right_lay.addWidget(self._pw_lbl)

        self.password = QLineEdit()
        self.password.setEchoMode(QLineEdit.Password)
        self.password.setMaxLength(256)
        self._eye_action = self.password.addAction(_eye_icon(False), QLineEdit.TrailingPosition)
        self._eye_action.triggered.connect(self._toggle_pw_visibility)
        self.password.textChanged.connect(self._on_password_typing)
        self._right_lay.addWidget(self.password)

        self._caps_lbl = QLabel("")
        self._caps_lbl.setObjectName("capsLabel")
        self._caps_lbl.hide()
        self._right_lay.addWidget(self._caps_lbl)

        self._confirm_lbl = QLabel(self)
        self._confirm_lbl.setObjectName("fieldLabel")
        self.confirm = QLineEdit(self)
        self.confirm.setEchoMode(QLineEdit.Password)
        self.confirm.setMaxLength(256)
        self.confirm.textChanged.connect(self._on_confirm_typing)
        self._match_lbl = QLabel("", self)
        self._match_lbl.setObjectName("warnLabel")
        self._confirm_lbl.hide()
        self.confirm.hide()
        self._match_lbl.hide()
        if first_run:
            self._right_lay.addWidget(self._confirm_lbl)
            self._right_lay.addWidget(self.confirm)
            self._right_lay.addWidget(self._match_lbl)
            self._confirm_lbl.show()
            self.confirm.show()

        self._error_banner = QLabel("")
        self._error_banner.setObjectName("errorBanner")
        self._error_banner.setWordWrap(True)
        self._error_banner.hide()
        self._right_lay.addWidget(self._error_banner)

        self._right_lay.addSpacing(8)
        self._submit_btn = QPushButton()
        self._submit_btn.setObjectName("primaryBtn")
        self._submit_btn.setAutoDefault(False)
        self._submit_btn.setDefault(False)
        self._submit_btn.setCursor(Qt.PointingHandCursor)
        self._submit_btn.clicked.connect(self.submit)
        self._right_lay.addWidget(self._submit_btn)

        exit_row = QHBoxLayout()
        exit_row.addStretch(1)
        self._exit_btn = QPushButton()
        self._exit_btn.setObjectName("exitBtn")
        self._exit_btn.setAutoDefault(False)
        self._exit_btn.setDefault(False)
        self._exit_btn.setCursor(Qt.PointingHandCursor)
        self._exit_btn.clicked.connect(self.reject)
        exit_row.addWidget(self._exit_btn)
        exit_row.addStretch(1)
        self._right_lay.addLayout(exit_row)

        self._right_lay.addStretch(1)
        card_lay.addWidget(self._right, 1)

        self._center_row.addWidget(self.card)
        self._center_row.addStretch(1)
        self._outer.addLayout(self._center_row)
        self._outer.addStretch(1)

        # Enter-key navigation (fixes first_run jumping straight to mismatch error)
        if first_run:
            self.username.returnPressed.connect(self.password.setFocus)
            self.password.returnPressed.connect(self.confirm.setFocus)
            self.confirm.returnPressed.connect(self.submit)
        else:
            self.password.returnPressed.connect(self.submit)
            if self._selected_username:
                self.password.setFocus()

        self._apply_texts()
        self.setWindowOpacity(0.0)

    def _keep_anim(self, anim):
        self._anims.append(anim)
        anim.finished.connect(lambda a=anim: self._anims.remove(a) if a in self._anims else None)

    def _apply_texts(self):
        L = strings.t
        bn = strings.LANG == 1
        self.setWindowTitle("ShopTill — " + (L("login_create") if self.first_run else L("login_welcome")))
        # Dynamic label avoids the import-time toggle bug in strings.py
        self._lang_btn.setText("English" if bn else "বাংলা")
        self._brand_tag.setText(L("login_start_hint"))
        self._brand_credit.setText(L("login_developed"))

        bullet_texts = (
            ["•  দ্রুত বারকোড বিলিং ও রিসিট", "•  রিয়েল-টাইম স্টক সতর্কতা", "•  নিরাপদ এনক্রিপ্টেড ব্যাকআপ"]
            if bn
            else ["•  Fast barcode billing & receipts", "•  Real-time low-stock alerts", "•  Encrypted local backups"]
        )
        for lbl, txt in zip(self._bullets, bullet_texts):
            lbl.setText(txt)

        self._heading.setText(L("login_create") if self.first_run else L("login_welcome"))
        self._subtitle.setText(L("login_subtitle"))
        self._user_lbl.setText(L("login_username") if self.first_run else L("login_choose"))
        self._pw_lbl.setText(L("login_password"))
        self.password.setPlaceholderText(L("login_password_hint"))
        self._confirm_lbl.setText(L("login_confirm"))
        self._caps_lbl.setText("⚠  Caps Lock চালু আছে" if bn else "⚠  Caps Lock is ON")
        if self._use_chips and self._chip_group:
            for btn in self._chip_group.buttons():
                uname = btn.property("username")
                role = btn.property("role")
                role_txt = ("অ্যাডমিন" if role == "admin" else "কর্মী") if bn else ("Admin" if role == "admin" else "Staff")
                btn.setText(f"{uname}  ·  {role_txt}")
        elif not self.first_run and isinstance(self.username, QComboBox):
            if self.username.count() > 0 and self.username.itemData(0) is None:
                self.username.setItemText(0, L("login_pick"))

        if not self._busy:
            self._submit_btn.setText(L("login_create") if self.first_run else L("login_signin"))
        else:
            self._submit_btn.setText("সাইন ইন হচ্ছে…" if bn else "Signing in…")
        self._exit_btn.setText(L("cancel"))
        if self.first_run:
            self.check_username(self.username.text())
            self._on_confirm_typing()

    def _toggle_language(self):
        strings.toggle()
        self._apply_texts()
        self._clear_error()

    def _select_chip(self, uname):
        self._selected_username = uname
        self._clear_error()
        self.password.setFocus()

    def _combo_changed(self, _idx):
        self._selected_username = self.username.currentData()
        self._clear_error()
        if self._selected_username:
            self.password.setFocus()

    def _toggle_pw_visibility(self):
        self._pw_visible = not self._pw_visible
        mode = QLineEdit.Normal if self._pw_visible else QLineEdit.Password
        self.password.setEchoMode(mode)
        self.confirm.setEchoMode(mode)
        self._eye_action.setIcon(_eye_icon(self._pw_visible))

    def _on_password_typing(self, _text):
        self._clear_error()
        self._caps_lbl.setVisible(_caps_lock_on())
        if self.first_run:
            self._on_confirm_typing()

    def _on_confirm_typing(self, _text=None):
        if not self.first_run or not self.confirm.text():
            self._match_lbl.hide()
            return
        if self.password.text() == self.confirm.text():
            self._match_lbl.setStyleSheet("color:#0f5c43; font-size:12px; font-weight:600;")
            self._match_lbl.setText("পাসওয়ার্ড মিলেছে" if strings.LANG == 1 else "Passwords match")
        else:
            self._match_lbl.setStyleSheet("color:#b45309; font-size:12px;")
            self._match_lbl.setText("পাসওয়ার্ড মেলেনি" if strings.LANG == 1 else "Passwords do not match")
        self._match_lbl.show()

    def check_username(self, value):
        v = value.strip()
        if v and len(v) < 3:
            self._user_warn.setText(
                "Username needs at least 3 characters. A single letter is not enough."
                if strings.LANG == 0
                else "ইউজারনেম অন্তত ৩ অক্ষরের হতে হবে। শুধু একটি অক্ষর দিলে হবে না।"
            )
            self._user_warn.show()
        else:
            self._user_warn.hide()

    def _show_error(self, message):
        self._error_banner.setText(message)
        self._error_banner.show()
        self._shake_card()

    def _clear_error(self):
        self._error_banner.hide()

    def _shake_card(self):
        anim = QVariantAnimation(self)
        anim.setDuration(260)
        anim.setStartValue(0.0)
        anim.setEndValue(1.0)
        offsets = [0, -10, 10, -7, 7, -3, 3, 0]

        def _step(val):
            idx = min(int(val * (len(offsets) - 1)), len(offsets) - 1)
            dx = offsets[idx] * 2
            self._center_row.setContentsMargins(max(0, dx), 0, max(0, -dx), 0)

        anim.valueChanged.connect(_step)
        anim.finished.connect(lambda: self._center_row.setContentsMargins(0, 0, 0, 0))
        self._keep_anim(anim)
        anim.start()

    def _set_busy(self, busy):
        self._busy = busy
        self._submit_btn.setEnabled(not busy)
        self._exit_btn.setEnabled(not busy)
        self._lang_btn.setEnabled(not busy)
        self.password.setEnabled(not busy)
        self.confirm.setEnabled(not busy)
        self.username.setEnabled(not busy)
        self._apply_texts()

    def showEvent(self, event):
        super().showEvent(event)
        if not self._shown_once:
            self._shown_once = True
            self._caps_lbl.setVisible(_caps_lock_on())
            fade = QPropertyAnimation(self, b"windowOpacity", self)
            fade.setDuration(220)
            fade.setStartValue(0.0)
            fade.setEndValue(1.0)
            fade.setEasingCurve(QEasingCurve.OutCubic)

            slide = QVariantAnimation(self)
            slide.setDuration(280)
            slide.setStartValue(14)
            slide.setEndValue(0)
            slide.setEasingCurve(QEasingCurve.OutCubic)
            slide.valueChanged.connect(
                lambda dy: self._right_lay.setContentsMargins(46, 26 + int(dy), 46, max(14, 28 - int(dy)))
            )
            slide.finished.connect(lambda: self._right_lay.setContentsMargins(46, 26, 46, 28))

            self._keep_anim(fade)
            self._keep_anim(slide)
            fade.start()
            slide.start()

    def closeEvent(self, event):
        if self._busy:
            event.ignore()
            return
        for anim in list(self._anims):
            anim.stop()
        super().closeEvent(event)

    def reject(self):
        if self._busy:
            return
        for anim in list(self._anims):
            anim.stop()
        super().reject()

    def _fade_accept(self):
        fade = QPropertyAnimation(self, b"windowOpacity", self)
        fade.setDuration(180)
        fade.setStartValue(self.windowOpacity())
        fade.setEndValue(0.0)
        fade.setEasingCurve(QEasingCurve.InCubic)
        fade.finished.connect(self.accept)
        self._keep_anim(fade)
        fade.start()

    def submit(self):
        if self._busy:
            return
        self._clear_error()
        bn = strings.LANG == 1
        if self.first_run:
            uname = self.username.text().strip()
            if len(uname) < 3:
                self._show_error(
                    "Please choose a username with at least 3 characters."
                    if not bn else "অন্তত ৩ অক্ষরের ইউজারনেম লিখুন।"
                )
                self.username.setFocus()
                return
            if self.password.text() != self.confirm.text():
                self._show_error("Passwords do not match." if not bn else "পাসওয়ার্ড মেলেনি।")
                self.confirm.setFocus()
                return
        else:
            uname = self._selected_username if self._use_chips else self.username.currentData()
            if not uname:
                self._show_error(
                    "Please select your user account."
                    if not bn else "আপনার ইউজার অ্যাকাউন্ট নির্বাচন করুন।"
                )
                return

        self._set_busy(True)
        self._worker = _AuthWorker(self.first_run, uname, self.password.text())
        self._worker.succeeded.connect(self._on_auth_ok)
        self._worker.failed.connect(self._on_auth_fail)
        self._worker.start()

    def _on_auth_ok(self, user):
        if self._worker is not None:
            self._worker.wait()
            self._worker = None
        self.user = user
        self._fade_accept()

    def _on_auth_fail(self, message):
        if self._worker is not None:
            self._worker.wait()
            self._worker = None
        self._set_busy(False)
        self._show_error(message)
        self.password.selectAll()
        self.password.setFocus()


def login(parent=None):
    first = not has_users()
    dialog = LoginDialog(first, parent)
    dialog.setWindowState(dialog.windowState() | Qt.WindowMaximized)
    if dialog.exec() == QDialog.Accepted:
        return dialog.user
    return None


class ChangePasswordDialog(QDialog):
    def __init__(self, user, parent=None):
        super().__init__(parent)
        self.user = user
        self.setWindowTitle("Change password")
        form = QFormLayout(self)
        self.old = QLineEdit(); self.old.setEchoMode(QLineEdit.Password)
        self.new = QLineEdit(); self.new.setEchoMode(QLineEdit.Password)
        self.confirm = QLineEdit(); self.confirm.setEchoMode(QLineEdit.Password)
        form.addRow("Current password", self.old)
        form.addRow("New password", self.new)
        form.addRow("Confirm new password", self.confirm)
        buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        buttons.accepted.connect(self.submit); buttons.rejected.connect(self.reject)
        form.addRow(buttons)

    def submit(self):
        try:
            rows = db.query("SELECT password_salt,password_hash FROM app_users WHERE user_id=%s AND is_active=1", (self.user["user_id"],))
            if not rows:
                raise ValueError("Account is unavailable.")
            _, old_hash = _password_hash(self.old.text(), bytes.fromhex(rows[0]["password_salt"]))
            if not hmac.compare_digest(old_hash, rows[0]["password_hash"]):
                raise ValueError("Current password is incorrect.")
            if self.new.text() != self.confirm.text():
                raise ValueError("New passwords do not match.")
            salt, digest = _password_hash(self.new.text())
            db.execute("UPDATE app_users SET password_salt=%s,password_hash=%s WHERE user_id=%s", (salt, digest, self.user["user_id"]))
            db.audit(self.user["user_id"], "password_changed", "")
            QMessageBox.information(self, "ShopTill", "Password changed successfully.")
            self.accept()
        except Exception as exc:
            import logging
            logging.getLogger("ShopTill").exception("Authentication or account operation failed")
            QMessageBox.warning(self, "ShopTill", str(exc))


class UserManager(QDialog):
    def __init__(self, current_user, parent=None):
        super().__init__(parent)
        self.current_user = current_user
        self.setWindowTitle("ShopTill — User accounts")
        self.resize(600, 360)
        root = QVBoxLayout(self)
        self.table = QTableWidget(0, 4)
        self.table.setHorizontalHeaderLabels(["Username", "Role", "Active", "User ID"])
        self.table.setColumnHidden(3, True)
        root.addWidget(self.table)
        row = QHBoxLayout()
        add = QPushButton("Add employee")
        add.clicked.connect(self.add_employee)
        toggle = QPushButton("Enable / disable selected")
        toggle.clicked.connect(self.toggle_selected)
        reset = QPushButton("Reset selected password")
        reset.clicked.connect(self.reset_password)
        row.addWidget(add); row.addWidget(toggle); row.addWidget(reset)
        root.addLayout(row)
        close = QDialogButtonBox(QDialogButtonBox.Close)
        close.rejected.connect(self.reject)
        close.accepted.connect(self.accept)
        root.addWidget(close)
        self.reload()

    def reload(self):
        users = db.query("SELECT user_id,username,role,is_active FROM app_users ORDER BY username")
        self.table.setRowCount(len(users))
        for r, u in enumerate(users):
            for c, value in enumerate((u["username"], u["role"], "Yes" if u["is_active"] else "No", u["user_id"])):
                self.table.setItem(r, c, QTableWidgetItem(str(value)))

    def add_employee(self):
        d = QDialog(self); d.setWindowTitle("Add employee")
        f = QFormLayout(d)
        name, pw = QLineEdit(), QLineEdit()
        pw.setEchoMode(QLineEdit.Password)
        role = QComboBox(); role.addItem("Employee", "employee"); role.addItem("Administrator", "admin")
        f.addRow("Username", name); f.addRow("Temporary password", pw); f.addRow("Role", role)
        buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        buttons.accepted.connect(d.accept); buttons.rejected.connect(d.reject); f.addRow(buttons)
        if d.exec() == QDialog.Accepted:
            try:
                create_user(name.text(), pw.text(), role.currentData(), self.current_user["user_id"])
                self.reload()
            except Exception as exc:
                QMessageBox.warning(self, "ShopTill", str(exc))

    def reset_password(self):
        r = self.table.currentRow()
        if r < 0:
            return
        uid = int(self.table.item(r, 3).text())
        if uid == self.current_user["user_id"]:
            QMessageBox.information(self, "ShopTill", "Use Change password for your own account.")
            return
        password, ok = QInputDialog.getText(self, "Reset password", "Temporary password:", QLineEdit.Password)
        if not ok:
            return
        try:
            salt, digest = _password_hash(password)
            db.execute("UPDATE app_users SET password_salt=%s,password_hash=%s WHERE user_id=%s", (salt, digest, uid))
            db.audit(self.current_user["user_id"], "password_reset", f"user_id={uid}")
            QMessageBox.information(self, "ShopTill", "Password reset. Give the temporary password to the employee securely.")
        except Exception as exc:
            import logging
            logging.getLogger("ShopTill").exception("Authentication or account operation failed")
            QMessageBox.warning(self, "ShopTill", str(exc))

    def toggle_selected(self):
        r = self.table.currentRow()
        if r < 0:
            return
        uid = int(self.table.item(r, 3).text())
        if uid == self.current_user["user_id"]:
            QMessageBox.warning(self, "ShopTill", "You cannot disable your own active session.")
            return
        active = self.table.item(r, 2).text() == "Yes"
        if active and self.table.item(r, 1).text() == "admin":
            admins = db.query("SELECT COUNT(*) AS n FROM app_users WHERE role='admin' AND is_active=1")[0]["n"]
            if admins <= 1:
                QMessageBox.warning(self, "ShopTill", "At least one active administrator must remain.")
                return
        db.execute("UPDATE app_users SET is_active=%s WHERE user_id=%s", (0 if active else 1, uid))
        db.audit(self.current_user["user_id"], "user_status_changed", f"user_id={uid}; active={not active}")
        self.reload()


def _backup_key(password, salt):
    kdf = PBKDF2HMAC(algorithm=hashes.SHA256(), length=32, salt=salt, iterations=480_000)
    return base64.urlsafe_b64encode(kdf.derive(password.encode("utf-8")))


def backup_database(parent=None):
    cfg = configparser.ConfigParser(interpolation=None)
    cfg.read(db.CONFIG_FILE, encoding="utf-8")
    s = cfg["mysql"]
    path, _ = QFileDialog.getSaveFileName(parent, "Save encrypted database backup", "ShopTill-backup.stbak", "Encrypted ShopTill backup (*.stbak)")
    if not path:
        return
    password, ok = QInputDialog.getText(parent, "Encrypt backup", "Backup encryption password:", QLineEdit.Password)
    if not ok:
        return
    executable = shutil.which("mysqldump") or shutil.which("mariadb-dump")
    if not executable:
        raise RuntimeError("mysqldump / mariadb-dump was not found. Install MySQL or MariaDB command-line tools.")
    env = os.environ.copy(); env["MYSQL_PWD"] = s["password"]
    cmd = [executable, "--host", s["host"], "--port", s["port"], "--user", s["user"],
           "--single-transaction", "--routines", "--triggers", s["database"]]
    temp_path = None
    try:
        with tempfile.NamedTemporaryFile(prefix="shoptill-", suffix=".sql", delete=False) as output:
            temp_path = output.name
            result = subprocess.run(cmd, stdout=output, stderr=subprocess.PIPE, env=env, check=False)
        if result.returncode:
            raise RuntimeError(result.stderr.decode(errors="replace") or "Database backup failed.")
        salt = secrets.token_bytes(16)
        token = Fernet(_backup_key(password, salt)).encrypt(Path(temp_path).read_bytes())
        Path(path).write_bytes(b"STBAK1" + salt + token)
        if os.name != "nt":
            os.chmod(path, 0o600)
    finally:
        if temp_path:
            Path(temp_path).unlink(missing_ok=True)
    db.audit(parent.user["user_id"], "database_backup", f"file={Path(path).name}")
    QMessageBox.information(parent, "ShopTill", "Encrypted backup completed. Keep the backup password separately; it cannot be recovered.")


def restore_database(parent=None):
    path, _ = QFileDialog.getOpenFileName(parent, "Restore encrypted database backup", "", "Encrypted ShopTill backup (*.stbak)")
    if not path:
        return
    answer = QMessageBox.warning(parent, "Restore database", "This will replace data in the configured database and may overwrite current records. Make a fresh backup first. Continue?", QMessageBox.Yes | QMessageBox.Cancel, QMessageBox.Cancel)
    if answer != QMessageBox.Yes:
        return
    password, ok = QInputDialog.getText(parent, "Decrypt backup", "Backup encryption password:", QLineEdit.Password)
    if not ok:
        return
    raw = Path(path).read_bytes()
    if len(raw) < 23 or raw[:6] != b"STBAK1":
        raise ValueError("This is not a valid ShopTill encrypted backup.")
    try:
        sql_bytes = Fernet(_backup_key(password, raw[6:22])).decrypt(raw[22:])
    except InvalidToken:
        raise ValueError("Incorrect backup password or damaged backup file.")
    cfg = configparser.ConfigParser(interpolation=None); cfg.read(db.CONFIG_FILE, encoding="utf-8"); s = cfg["mysql"]
    executable = shutil.which("mysql") or shutil.which("mariadb")
    if not executable:
        raise RuntimeError("mysql / mariadb command-line client was not found.")
    env = os.environ.copy(); env["MYSQL_PWD"] = s["password"]
    cmd = [executable, "--host", s["host"], "--port", s["port"], "--user", s["user"], s["database"]]
    temp_path = None
    try:
        with tempfile.NamedTemporaryFile(prefix="shoptill-restore-", suffix=".sql", delete=False) as source:
            temp_path = source.name
            source.write(sql_bytes)
        if os.name != "nt":
            os.chmod(temp_path, 0o600)
        with open(temp_path, "rb") as source:
            result = subprocess.run(cmd, stdin=source, stderr=subprocess.PIPE, env=env, check=False)
        if result.returncode:
            raise RuntimeError(result.stderr.decode(errors="replace") or "Database restore failed.")
    finally:
        if temp_path:
            Path(temp_path).unlink(missing_ok=True)
    db.audit(parent.user["user_id"], "database_restore", f"file={Path(path).name}")
    QMessageBox.information(parent, "ShopTill", "Database restore completed. Restart ShopTill if data does not refresh.")


class AuditViewer(QDialog):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("ShopTill — Security audit log")
        self.resize(850, 480)
        layout = QVBoxLayout(self)
        table = QTableWidget(0, 4)
        table.setHorizontalHeaderLabels(["Time", "User ID", "Action", "Details"])
        rows = db.query("SELECT created_at,user_id,action,details FROM audit_logs ORDER BY log_id DESC LIMIT 1000")
        table.setRowCount(len(rows))
        for r, item in enumerate(rows):
            values = (item["created_at"], item["user_id"] or "System", item["action"], item["details"])
            for c, value in enumerate(values):
                table.setItem(r, c, QTableWidgetItem(str(value)))
        table.resizeColumnsToContents()
        layout.addWidget(table)
        close = QPushButton("Close")
        close.clicked.connect(self.accept)
        layout.addWidget(close)
