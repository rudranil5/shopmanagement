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


class LoginDialog(QDialog):
    def __init__(self, first_run=False, parent=None):
        super().__init__(parent)
        self.first_run = first_run
        self.user = None
        L = strings.t
        self.setWindowTitle("ShopTill — " + (L("login_create") if first_run else L("login_welcome")))
        icon_path = _resource_path("assets/ShopTill.ico")
        if icon_path.is_file():
            self.setWindowIcon(QIcon(str(icon_path)))
        self.setMinimumSize(900, 560)
        self.setStyleSheet("""
            QDialog { background:#f4f7f5; }
            QFrame#brandPanel { background:#0f5c43; border:0; }
            QLabel#brandTitle { color:#ffffff; font-size:34pt; font-weight:800; }
            QLabel#brandTag { color:#e5f3eb; font-size:13pt; }
            QLabel#formTitle { color:#123b2c; font-size:25pt; font-weight:700; }
            QLabel#muted { color:#63786e; font-size:11pt; }
            QLabel#fieldLabel { color:#183c2d; font-size:11pt; font-weight:600; }
            QLineEdit, QComboBox { color:#142d22; background:#ffffff; selection-background-color:#0f5c43;
                selection-color:#ffffff; border:1px solid #a9c3b5; border-radius:9px;
                padding:13px 14px; min-height:24px; font-size:12pt; }
            QComboBox:!editable { color:#142d22; }
            QComboBox QAbstractItemView { color:#142d22; background:#ffffff; selection-background-color:#d9eee3;
                selection-color:#10291d; outline:0; padding:5px; }
            QPushButton { background:#0f5c43; color:white; border:0; border-radius:9px;
                padding:13px 22px; font-size:12pt; font-weight:700; min-width:110px; }
            QPushButton:hover { background:#0a4432; }
            QPushButton:disabled { background:#9aaba2; }
        """)
        outer = QHBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)
        brand = QFrame(); brand.setObjectName("brandPanel")
        brand_layout = QVBoxLayout(brand)
        brand_layout.setContentsMargins(45, 45, 45, 45)
        brand_layout.setAlignment(Qt.AlignCenter)
        logo = QLabel(); logo.setAlignment(Qt.AlignCenter)
        self.logo_movie = QMovie(str(_resource_path("assets/ShopTill-loading.gif")))
        self.logo_movie.setScaledSize(QSize(250, 250))
        if self.logo_movie.isValid():
            logo.setMovie(self.logo_movie); self.logo_movie.start()
        else:
            logo.setPixmap(QPixmap(str(_resource_path("assets/ShopTill.png"))))
        brand_layout.addWidget(logo)
        title = QLabel("ShopTill"); title.setObjectName("brandTitle"); title.setAlignment(Qt.AlignCenter)
        brand_layout.addWidget(title)
        tagline = QLabel(L("login_start_hint")); tagline.setObjectName("brandTag"); tagline.setAlignment(Qt.AlignCenter)
        brand_layout.addWidget(tagline)
        credit = QLabel(L("login_developed")); credit.setObjectName("brandTag"); credit.setAlignment(Qt.AlignCenter)
        brand_layout.addSpacing(18); brand_layout.addWidget(credit)
        outer.addWidget(brand, 5)

        right = QWidget(); right_layout = QVBoxLayout(right)
        right_layout.setContentsMargins(65, 55, 65, 55)
        right_layout.addStretch(1)
        heading = QLabel(L("login_create") if first_run else L("login_welcome")); heading.setObjectName("formTitle")
        right_layout.addWidget(heading)
        subtitle = QLabel(L("login_subtitle")); subtitle.setObjectName("muted")
        right_layout.addWidget(subtitle)
        right_layout.addSpacing(30)
        form = QFormLayout(); form.setVerticalSpacing(18); form.setHorizontalSpacing(18)
        if first_run:
            self.username = QLineEdit(); self.username.setMaxLength(64)
        else:
            self.username = QComboBox(); self.username.setEditable(False)
            self.username.addItem(L("login_pick"), None)
            try:
                rows = db.query("SELECT username FROM app_users WHERE is_active=1 ORDER BY username")
                for row in rows: self.username.addItem(row["username"], row["username"])
            except Exception:
                pass
            self.username.setCurrentIndex(0)
        self.password = QLineEdit(); self.password.setPlaceholderText(L("login_password_hint"))
        self.password.setEchoMode(QLineEdit.Password); self.password.setMaxLength(256)
        self.confirm = QLineEdit(); self.confirm.setEchoMode(QLineEdit.Password); self.confirm.setMaxLength(256)
        form.addRow(L("login_username") if first_run else L("login_choose"), self.username)
        form.addRow(L("login_password"), self.password)
        if first_run: form.addRow(L("login_confirm"), self.confirm)
        right_layout.addLayout(form)
        self.warning = QLabel(""); self.warning.setStyleSheet("color:#b45309; font-size:10pt;"); self.warning.setWordWrap(True)
        right_layout.addWidget(self.warning)
        right_layout.addSpacing(18)
        buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        buttons.button(QDialogButtonBox.Ok).setText(L("login_create") if first_run else L("login_signin"))
        buttons.button(QDialogButtonBox.Cancel).setText(L("cancel"))
        buttons.accepted.connect(self.submit); buttons.rejected.connect(self.reject)
        right_layout.addWidget(buttons)
        right_layout.addStretch(1)
        outer.addWidget(right, 6)
        if first_run: self.username.textChanged.connect(self.check_username)
        self.password.returnPressed.connect(self.submit)

    def check_username(self, value):
        if value.strip() and len(value.strip()) < 3:
            self.warning.setText("Username needs at least 3 characters. A single letter is not enough." if strings.LANG == 0 else "ইউজারনেম অন্তত ৩ অক্ষরের হতে হবে। শুধু একটি অক্ষর দিলে হবে না।")
        else:
            self.warning.clear()

    def submit(self):
        try:
            if self.first_run:
                if len(self.username.text().strip()) < 3:
                    raise ValueError("Please choose a username with at least 3 characters." if strings.LANG == 0 else "অন্তত ৩ অক্ষরের ইউজারনেম লিখুন।")
                if self.password.text() != self.confirm.text(): raise ValueError("Passwords do not match.")
                create_user(self.username.text(), self.password.text(), "admin")
                self.user = authenticate(self.username.text(), self.password.text())
            else:
                selected = self.username.currentData()
                if not selected: raise ValueError("Please select your user account from the dropdown.")
                self.user = authenticate(selected, self.password.text())
                if not self.user: raise ValueError("Incorrect password, or this account is disabled.")
            self.accept()
        except Exception as exc:
            import logging
            logging.getLogger("ShopTill").exception("Login/account setup failed")
            QMessageBox.warning(self, "ShopTill", str(exc))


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
