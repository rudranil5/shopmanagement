"""Dokaan local authentication, user administration and manual DB recovery."""
import hashlib
import hmac
import os
import secrets
import sys
from pathlib import Path

from PySide6.QtCore import Qt, QSize
from PySide6.QtGui import QIcon, QPixmap
from PySide6.QtWidgets import (QApplication, QCheckBox, QDialog, QDialogButtonBox, QFormLayout,
    QHBoxLayout, QInputDialog, QLabel, QLineEdit, QMessageBox, QPushButton, QTableWidget,
    QTableWidgetItem, QComboBox, QFrame, QVBoxLayout, QWidget, QFileDialog)

import ctypes
import math
import time
from PySide6.QtCore import (QEasingCurve, QEvent, QPointF, QPropertyAnimation,
                            QRectF, QThread, QTimer, QVariantAnimation, Signal)
from PySide6.QtGui import (QBrush, QColor, QConicalGradient, QFont,
                           QLinearGradient, QPainter, QPainterPath, QPen,
                           QRadialGradient)
from PySide6.QtWidgets import (QButtonGroup, QGraphicsDropShadowEffect,
                               QGridLayout, QSizePolicy)

import backup
import db
import strings

ITERATIONS = 600_000
MIN_PASSWORD_LEN = backup.MIN_PASSWORD_LEN


def validate_password(password):
    """Enforce minimum 3-character password rule (rejects empty/whitespace-only)."""
    backup.validate_password(password)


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
    validate_password(password)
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


def _draw_check_path(progress, cx, cy, size):
    """Return a partial or complete vector checkmark QPainterPath for progress in [0, 1]."""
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


def _feature_icon(kind, color="#f7be2d"):
    """Draw tiny crisp vector icons for the brand panel feature chips."""
    pix = QPixmap(20, 20)
    pix.fill(Qt.transparent)
    p = QPainter(pix)
    p.setRenderHint(QPainter.Antialiasing, True)
    c = QColor(color)
    p.setPen(QPen(c, 1.7, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
    p.setBrush(Qt.NoBrush)
    if kind == "bolt":
        path = QPainterPath()
        path.moveTo(11.5, 2.5)
        path.lineTo(4.5, 11.2)
        path.lineTo(9.8, 11.2)
        path.lineTo(8.5, 17.5)
        path.lineTo(15.5, 8.8)
        path.lineTo(10.2, 8.8)
        path.closeSubpath()
        p.setBrush(QColor(c.red(), c.green(), c.blue(), 45))
        p.drawPath(path)
    elif kind == "pulse":
        path = QPainterPath()
        path.moveTo(2.0, 10.8)
        path.lineTo(6.0, 10.8)
        path.lineTo(8.2, 4.5)
        path.lineTo(11.6, 15.5)
        path.lineTo(14.0, 9.2)
        path.lineTo(18.0, 9.2)
        p.drawPath(path)
    else:
        path = QPainterPath()
        path.moveTo(10.0, 2.4)
        path.lineTo(16.2, 5.0)
        path.lineTo(15.7, 10.6)
        path.quadTo(15.2, 15.2, 10.0, 17.6)
        path.quadTo(4.8, 15.2, 4.3, 10.6)
        path.lineTo(3.8, 5.0)
        path.closeSubpath()
        p.setBrush(QColor(c.red(), c.green(), c.blue(), 38))
        p.drawPath(path)
        p.drawPath(_draw_check_path(1.0, 10.0, 10.0, 6.4))
    p.end()
    return pix


def _avatar_pixmap(letter, role="employee", size=34):
    """Draw a tiny rounded monogram badge for quick account selector cards."""
    pix = QPixmap(size, size)
    pix.fill(Qt.transparent)
    p = QPainter(pix)
    p.setRenderHint(QPainter.Antialiasing, True)
    grad = QLinearGradient(0, 0, size, size)
    if role == "admin":
        grad.setColorAt(0.0, QColor("#127555"))
        grad.setColorAt(1.0, QColor("#094230"))
    else:
        grad.setColorAt(0.0, QColor("#366677"))
        grad.setColorAt(1.0, QColor("#214350"))
    p.setPen(QPen(QColor(247, 190, 45, 190) if role == "admin" else QColor(255, 255, 255, 65), 1.5))
    p.setBrush(grad)
    p.drawEllipse(QRectF(1.5, 1.5, size - 3, size - 3))
    f = QFont()
    f.setPixelSize(int(size * 0.44))
    f.setWeight(QFont.Bold)
    p.setFont(f)
    p.setPen(QColor("#ffffff"))
    p.drawText(QRectF(0, 0, size, size), Qt.AlignCenter, (letter or "U").upper()[:1])
    p.end()
    return pix


def _password_strength(pw):
    """Advisory 0..4 visual meter score (min 3 characters is enforced by validate_password)."""
    if not pw:
        return 0
    score = 0
    if len(pw) >= 6:
        score += 1
    if len(pw) >= 10:
        score += 1
    if any(c.isupper() for c in pw) and any(c.islower() for c in pw):
        score += 1
    if any(c.isdigit() for c in pw) or any(not c.isalnum() for c in pw):
        score += 1
    return max(1, score)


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
            logging.getLogger("Dokaan").exception("Login/account setup failed")
            self.failed.emit(str(exc))


class _CardProgressStrip(QWidget):
    """Thin 4 px top-edge animated strip showing login verification state."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFixedHeight(4)
        self._mode = "idle"
        self._start_t = time.monotonic()
        self._timer = QTimer(self)
        self._timer.setInterval(25)  # ~40 FPS only while active
        self._timer.timeout.connect(self._tick)

    def set_mode(self, mode):
        self._mode = mode
        self._start_t = time.monotonic()
        if mode in ("busy", "error", "success"):
            if not self._timer.isActive():
                self._timer.start()
        else:
            self._timer.stop()
        self.update()

    def stop(self):
        self._timer.stop()
        self._mode = "idle"

    def _tick(self):
        elapsed = time.monotonic() - self._start_t
        if self._mode == "error" and elapsed >= 0.75:
            self._mode = "idle"
            self._timer.stop()
        self.update()

    def paintEvent(self, _event):
        if self._mode == "idle":
            return
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing, True)
        # Leave right-corner clearance so the strip stays inside the 20 px rounded card edge.
        w = max(1.0, float(self.width()) - 18.0)
        h = float(self.height())
        strip_rect = QRectF(0, 0, w, h)
        clip = QPainterPath()
        clip.addRoundedRect(strip_rect, 2, 2)
        p.setClipPath(clip)
        elapsed = time.monotonic() - self._start_t

        if self._mode == "busy":
            p.fillRect(strip_rect, QColor(15, 92, 67, 26))
            pos = 0.5 + 0.5 * math.sin(elapsed * 3.6 - math.pi / 2)
            seg_w = w * 0.42
            x = (w - seg_w) * pos
            grad = QLinearGradient(x, 0, x + seg_w, 0)
            grad.setColorAt(0.0, QColor(16, 185, 129, 40))
            grad.setColorAt(0.45, QColor("#0f5c43"))
            grad.setColorAt(0.85, QColor("#f7be2d"))
            grad.setColorAt(1.0, QColor(247, 190, 45, 40))
            p.setPen(Qt.NoPen)
            p.setBrush(grad)
            p.drawRoundedRect(QRectF(x, 0, seg_w, h), 2, 2)
        elif self._mode == "error":
            alpha = max(0, int(235 * (1.0 - elapsed / 0.75)))
            p.fillRect(strip_rect, QColor(220, 38, 38, alpha))
        elif self._mode == "success":
            grad = QLinearGradient(0, 0, w, 0)
            grad.setColorAt(0.0, QColor("#0f5c43"))
            grad.setColorAt(0.55, QColor("#10b981"))
            grad.setColorAt(1.0, QColor("#f7be2d"))
            p.fillRect(strip_rect, grad)
        p.end()


class _LoadingButton(QPushButton):
    """Primary emerald gradient button with built-in gold spinner and sheen shimmer."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self._loading = False
        self._hovered = False
        self._pressed = False
        self._loading_label = "Verifying…"
        self._start_t = time.monotonic()
        self._timer = QTimer(self)
        self._timer.setInterval(25)
        self._timer.timeout.connect(self.update)
        self.setMinimumHeight(46)
        self.setCursor(Qt.PointingHandCursor)
        self.setAutoDefault(False)
        self.setDefault(False)

    def set_loading(self, loading, label=""):
        self._loading = loading
        if label:
            self._loading_label = label
        self.setEnabled(not loading)
        if loading:
            self._start_t = time.monotonic()
            self._timer.start()
        else:
            self._timer.stop()
        self.update()

    def stop(self):
        self._timer.stop()

    def enterEvent(self, event):
        self._hovered = True
        self.update()
        super().enterEvent(event)

    def leaveEvent(self, event):
        self._hovered = False
        self._pressed = False
        self.update()
        super().leaveEvent(event)

    def mousePressEvent(self, event):
        self._pressed = True
        self.update()
        super().mousePressEvent(event)

    def mouseReleaseEvent(self, event):
        self._pressed = False
        self.update()
        super().mouseReleaseEvent(event)

    def paintEvent(self, _event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing, True)
        rect = QRectF(0.5, 0.5, self.width() - 1, self.height() - 1)
        path = QPainterPath()
        path.addRoundedRect(rect, 11, 11)
        p.setClipPath(path)

        grad = QLinearGradient(0, 0, self.width(), self.height())
        if self._loading:
            grad.setColorAt(0.0, QColor("#0a4a35"))
            grad.setColorAt(0.65, QColor("#0e5c42"))
            grad.setColorAt(1.0, QColor("#184f36"))
        elif self._pressed:
            grad.setColorAt(0.0, QColor("#093f2d"))
            grad.setColorAt(1.0, QColor("#062e21"))
        elif self._hovered and self.isEnabled():
            grad.setColorAt(0.0, QColor("#147857"))
            grad.setColorAt(1.0, QColor("#0b4d38"))
        else:
            grad.setColorAt(0.0, QColor("#0f5c43"))
            grad.setColorAt(1.0, QColor("#094230"))
        p.fillRect(rect, grad)

        # Subtle top glass edge highlight
        p.setPen(QPen(QColor(255, 255, 255, 42), 1.0))
        p.drawLine(QPointF(12, 1.5), QPointF(self.width() - 12, 1.5))

        f = QFont()
        f.setPixelSize(14)
        f.setWeight(QFont.Bold)
        p.setFont(f)

        if self._loading:
            elapsed = time.monotonic() - self._start_t
            sweep = (elapsed * 1.15) % 1.6 - 0.3
            sx = self.width() * sweep
            shimmer = QLinearGradient(sx - 55, 0, sx + 55, 0)
            shimmer.setColorAt(0.0, QColor(255, 255, 255, 0))
            shimmer.setColorAt(0.5, QColor(247, 190, 45, 58))
            shimmer.setColorAt(1.0, QColor(255, 255, 255, 0))
            p.fillRect(rect, shimmer)

            dots = "." * (int(elapsed * 3.0) % 4)
            txt = f"{self._loading_label}{dots}"
            metrics = p.fontMetrics()
            tw = metrics.horizontalAdvance(self._loading_label + "...")
            start_x = (self.width() - (tw + 26)) / 2
            cy = self.height() / 2.0

            spin_r = QRectF(start_x, cy - 8, 16, 16)
            p.setBrush(Qt.NoBrush)
            p.setPen(QPen(QColor(255, 255, 255, 55), 2.3))
            p.drawEllipse(spin_r)
            p.setPen(QPen(QColor("#f7be2d"), 2.5, Qt.SolidLine, Qt.RoundCap))
            angle = -(elapsed * 340.0) % 360.0
            p.drawArc(spin_r, int(angle * 16), int(-115 * 16))

            p.setPen(QColor("#ffffff"))
            p.drawText(QRectF(start_x + 24, 0, tw + 12, self.height()),
                       Qt.AlignVCenter | Qt.AlignLeft, txt)
        else:
            p.setPen(QColor("#ffffff") if self.isEnabled() else QColor(255, 255, 255, 160))
            p.drawText(rect, Qt.AlignCenter, self.text())

        p.setClipping(False)
        p.setPen(QPen(QColor(247, 190, 45, 120 if self._loading else 45), 1.1))
        p.setBrush(Qt.NoBrush)
        p.drawRoundedRect(rect, 11, 11)
        p.end()


class _AnimatedBrandPanel(QFrame):
    """Low-CPU (~25 FPS) animated emerald brand panel with ambient orbs & barcode motif."""

    def __init__(self, logo_path, parent=None):
        super().__init__(parent)
        self.setObjectName("brandPanel")
        self._start_t = time.monotonic()
        self._logo_pix = QPixmap(str(logo_path)) if logo_path and Path(logo_path).is_file() else QPixmap()
        self._badge_cache = self._build_badge_cache()
        self._orbs = (
            (0.18, 0.22, 130.0, 0.17, 0.21, 0.0, QColor(52, 211, 153, 26)),
            (0.86, 0.78, 145.0, 0.15, 0.18, 2.1, QColor(247, 190, 45, 32)),
            (0.75, 0.16, 86.0, 0.23, 0.19, 4.0, QColor(255, 255, 255, 15)),
        )
        self._bars = (3, 1, 2, 1, 4, 1, 2, 3, 1, 1, 3, 2, 1, 4, 2, 1, 2, 1, 3, 1, 2, 2, 1, 3)

        self._timer = QTimer(self)
        self._timer.setInterval(40)  # ~25 FPS, gentle on shop PCs
        self._timer.timeout.connect(self.update)

    def _build_badge_cache(self):
        size = 112
        pix = QPixmap(size, size)
        pix.fill(Qt.transparent)
        bp = QPainter(pix)
        bp.setRenderHint(QPainter.Antialiasing, True)
        bp.setRenderHint(QPainter.SmoothPixmapTransform, True)
        bp.setBrush(QColor("#083828"))
        bp.setPen(QPen(QColor(247, 190, 45, 190), 2.4))
        bp.drawEllipse(QRectF(4, 4, size - 8, size - 8))
        if not self._logo_pix.isNull():
            clip = QPainterPath()
            clip.addEllipse(QRectF(9, 9, size - 18, size - 18))
            bp.setClipPath(clip)
            scaled = self._logo_pix.scaled(76, 76, Qt.KeepAspectRatio, Qt.SmoothTransformation)
            bp.drawPixmap(int(size / 2 - scaled.width() / 2), int(size / 2 - scaled.height() / 2), scaled)
        bp.end()
        return pix

    def start(self):
        if not self._timer.isActive():
            self._timer.start()

    def stop(self):
        self._timer.stop()

    def showEvent(self, event):
        super().showEvent(event)
        self.start()

    def hideEvent(self, event):
        self.stop()
        super().hideEvent(event)

    def paintEvent(self, _event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing, True)
        w, h = float(self.width()), float(self.height())
        elapsed = time.monotonic() - self._start_t

        # Rounded left seam, straight right seam touching white form panel
        path = QPainterPath()
        path.addRoundedRect(QRectF(0, 0, w + 20, h), 20, 20)
        p.setClipPath(path)

        grad = QLinearGradient(0, 0, w, h)
        grad.setColorAt(0.0, QColor("#0e5c42"))
        grad.setColorAt(0.55, QColor("#083929"))
        grad.setColorAt(1.0, QColor("#041d15"))
        p.fillRect(self.rect(), grad)

        # Subtle architectural dot pattern
        p.setPen(QColor(255, 255, 255, 11))
        for gx in range(20, int(w), 28):
            for gy in range(20, int(h), 28):
                p.drawPoint(gx, gy)

        # Drifting bokeh orbs
        p.setPen(Qt.NoPen)
        for bx, by, r, fx, fy, phase, col in self._orbs:
            cx = w * bx + math.sin(elapsed * fx + phase) * 26.0
            cy = h * by + math.cos(elapsed * fy + phase) * 22.0
            rg = QRadialGradient(QPointF(cx, cy), r)
            rg.setColorAt(0.0, col)
            rg.setColorAt(1.0, QColor(col.red(), col.green(), col.blue(), 0))
            p.setBrush(rg)
            p.drawEllipse(QPointF(cx, cy), r, r)

        # Top edge subtle sheen
        p.setPen(QPen(QColor(247, 190, 45, 70), 1.2))
        p.drawLine(QPointF(22, 1.0), QPointF(w - 1, 1.0))

        # Orbiting precision arc + logo badge at upper-middle center
        bcx = w / 2.0
        bcy = 132.0
        outer_r = QRectF(bcx - 68, bcy - 68, 136, 136)
        p.setBrush(Qt.NoBrush)
        p.setPen(QPen(QColor(255, 255, 255, 22), 1.5))
        p.drawEllipse(outer_r)

        p.setPen(QPen(QColor(247, 190, 45, 165), 2.5, Qt.SolidLine, Qt.RoundCap))
        ang = (elapsed * 42.0) % 360.0
        p.drawArc(outer_r, int(-ang * 16), int(-72 * 16))
        p.setPen(QPen(QColor(52, 211, 153, 120), 1.8, Qt.SolidLine, Qt.RoundCap))
        p.drawArc(outer_r.adjusted(6, 6, -6, -6), int((ang * 1.4) * 16), int(48 * 16))

        p.drawPixmap(int(bcx - 56), int(bcy - 56), self._badge_cache)

        # Subtle periodic laser scan shimmer across the emblem badge
        cycle = elapsed % 3.8
        if cycle < 1.1:
            t_scan = cycle / 1.1
            sy = (bcy - 44) + t_scan * 88.0
            fade = math.sin(t_scan * math.pi)
            clip_b = QPainterPath()
            clip_b.addEllipse(QRectF(bcx - 49, bcy - 49, 98, 98))
            p.save()
            p.setClipPath(clip_b)
            lg = QLinearGradient(bcx - 48, sy, bcx + 48, sy)
            lg.setColorAt(0.0, QColor(247, 190, 45, 0))
            lg.setColorAt(0.5, QColor(255, 222, 118, int(135 * fade)))
            lg.setColorAt(1.0, QColor(247, 190, 45, 0))
            p.setPen(QPen(QBrush(lg), 2.0))
            p.drawLine(QPointF(bcx - 48, sy), QPointF(bcx + 48, sy))
            p.restore()

        # Subtle decorative POS barcode motif near bottom above footer
        bar_total_w = sum(self._bars) * 2.1 + len(self._bars) * 1.5
        bx_pos = (w - bar_total_w) / 2.0
        by_top = h - 70.0
        scan_x = ((elapsed * 0.45) % 1.0) * bar_total_w + bx_pos
        p.setPen(Qt.NoPen)
        for bw in self._bars:
            pw = bw * 2.1
            dist = abs((bx_pos + pw / 2) - scan_x)
            glow = max(0.0, 1.0 - dist / 26.0)
            p.setBrush(QColor(247, 190, 45, int(36 + glow * 80)))
            p.drawRoundedRect(QRectF(bx_pos, by_top, pw, 16), 0.8, 0.8)
            bx_pos += pw + 1.5

        p.end()


class _WelcomeOverlay(QWidget):
    """Stylish emerald success reveal overlay inside the login card before opening Dokaan."""

    def __init__(self, card, logo_path=None):
        super().__init__(card)
        self._card = card
        self._logo = QPixmap(str(logo_path)) if logo_path and Path(logo_path).is_file() else QPixmap()
        self._alpha = 0.0
        self._check_t = 0.0
        self._bar_t = 0.0
        self._ripple_t = 0.0
        self._username = ""
        self._role = "employee"
        self._bn = False
        self._first_run = False
        self._stopped = False
        self._anims = []
        self._timers = []
        self.setAttribute(Qt.WA_TransparentForMouseEvents, False)
        self.hide()

    def _schedule(self, delay_ms, fn):
        t = QTimer(self)
        t.setSingleShot(True)
        t.setInterval(delay_ms)
        t.timeout.connect(fn)
        self._timers.append(t)
        t.start()

    def play(self, username, role, bn, on_done, first_run=False):
        self.stop()
        self._stopped = False
        self._username = username
        self._role = role
        self._bn = bn
        self._first_run = first_run
        self._alpha = 0.0
        self._check_t = 0.0
        self._bar_t = 0.0
        self._ripple_t = 0.0
        self.setGeometry(self._card.rect())
        self.raise_()
        self.show()

        def _make_anim(duration, setter, curve=QEasingCurve.OutCubic):
            anim = QVariantAnimation(self)
            anim.setDuration(duration)
            anim.setStartValue(0.0)
            anim.setEndValue(1.0)
            anim.setEasingCurve(curve)
            anim.valueChanged.connect(lambda v: (setter(float(v)), self.update()))
            self._anims.append(anim)
            return anim

        a_fade = _make_anim(240, lambda v: setattr(self, "_alpha", v), QEasingCurve.OutCubic)
        a_check = _make_anim(340, lambda v: setattr(self, "_check_t", v), QEasingCurve.OutCubic)
        a_ripple = _make_anim(600, lambda v: setattr(self, "_ripple_t", v), QEasingCurve.OutQuad)
        a_bar = _make_anim(660, lambda v: setattr(self, "_bar_t", v), QEasingCurve.InOutCubic)

        a_fade.start()
        a_bar.start()
        self._schedule(110, lambda: None if self._stopped else a_check.start())
        self._schedule(100, lambda: None if self._stopped else a_ripple.start())
        self._schedule(740, lambda: None if self._stopped else on_done())

    def stop(self):
        self._stopped = True
        for t in list(self._timers):
            t.stop()
        self._timers.clear()
        for anim in list(self._anims):
            anim.stop()
        self._anims.clear()

    def paintEvent(self, _event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing, True)
        p.setOpacity(self._alpha)

        w, h = float(self.width()), float(self.height())
        rect = QRectF(0, 0, w, h)
        clip = QPainterPath()
        clip.addRoundedRect(rect, 20, 20)
        p.setClipPath(clip)

        bg = QLinearGradient(0, 0, w, h)
        bg.setColorAt(0.0, QColor("#0d573e"))
        bg.setColorAt(0.5, QColor("#073626"))
        bg.setColorAt(1.0, QColor("#041c14"))
        p.fillRect(rect, bg)

        cx, cy = w / 2.0, h * 0.40
        aura = QRadialGradient(QPointF(cx, cy), 190.0)
        aura.setColorAt(0.0, QColor(247, 190, 45, 72))
        aura.setColorAt(1.0, QColor(247, 190, 45, 0))
        p.setPen(Qt.NoPen)
        p.setBrush(aura)
        p.drawEllipse(QPointF(cx, cy), 190.0, 190.0)

        if self._ripple_t > 0.0:
            rr = 54.0 + 78.0 * self._ripple_t
            ra = int(170 * (1.0 - self._ripple_t))
            p.setBrush(Qt.NoBrush)
            p.setPen(QPen(QColor(247, 190, 45, ra), 2.5))
            p.drawEllipse(QPointF(cx, cy), rr, rr)

        p.setBrush(QColor("#0a4531"))
        p.setPen(QPen(QColor(255, 255, 255, 36), 1.5))
        p.drawEllipse(QPointF(cx, cy), 52.0, 52.0)

        p.setBrush(Qt.NoBrush)
        p.setPen(QPen(QColor("#f7be2d"), 4.0, Qt.SolidLine, Qt.RoundCap))
        p.drawArc(QRectF(cx - 52, cy - 52, 104, 104), 90 * 16, int(-360.0 * self._check_t * 16))

        if self._check_t > 0.08:
            ck_prog = min(1.0, (self._check_t - 0.08) / 0.85)
            p.setPen(QPen(QColor("#f7be2d"), 5.5, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
            p.drawPath(_draw_check_path(ck_prog, cx, cy, 42.0))

        if self._bn:
            greet = f"স্বাগতম, {self._username}"
        else:
            greet = f"Welcome, {self._username}" if self._first_run else f"Welcome back, {self._username}"
        f_title = QFont()
        f_title.setPixelSize(28)
        f_title.setWeight(QFont.Bold)
        p.setFont(f_title)
        p.setPen(QColor("#ffffff"))
        p.drawText(QRectF(40, cy + 72, w - 80, 38), Qt.AlignCenter, greet)

        role_txt = (
            ("অ্যাডমিনিস্ট্রেটর" if self._role == "admin" else "কর্মী")
            if self._bn
            else ("ADMINISTRATOR" if self._role == "admin" else "STAFF")
        )
        f_pill = QFont()
        f_pill.setPixelSize(11)
        f_pill.setWeight(QFont.Bold)
        f_pill.setLetterSpacing(QFont.AbsoluteSpacing, 1.4)
        p.setFont(f_pill)
        pill_w = max(92, p.fontMetrics().horizontalAdvance(role_txt) + 28)
        pill_r = QRectF(cx - pill_w / 2.0, cy + 118, pill_w, 24)
        p.setPen(QPen(QColor(247, 190, 45, 160), 1.0))
        p.setBrush(QColor(247, 190, 45, 34))
        p.drawRoundedRect(pill_r, 12, 12)
        p.setPen(QColor("#fde08d"))
        p.drawText(pill_r, Qt.AlignCenter, role_txt)

        bar_w = min(280.0, w - 160.0)
        bar_r = QRectF(cx - bar_w / 2.0, h - 88, bar_w, 5)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(255, 255, 255, 32))
        p.drawRoundedRect(bar_r, 2.5, 2.5)
        if self._bar_t > 0.0:
            fg = QLinearGradient(bar_r.left(), 0, bar_r.right(), 0)
            fg.setColorAt(0.0, QColor("#10b981"))
            fg.setColorAt(1.0, QColor("#f7be2d"))
            p.setBrush(fg)
            p.drawRoundedRect(QRectF(bar_r.left(), bar_r.top(), bar_w * self._bar_t, 5), 2.5, 2.5)

        f_sub = QFont()
        f_sub.setPixelSize(13)
        f_sub.setWeight(QFont.DemiBold)
        p.setFont(f_sub)
        p.setPen(QColor("#cfe6db"))
        sub_txt = "আপনার ওয়ার্কস্পেস খুলছে…" if self._bn else "Opening your workspace…"
        p.drawText(QRectF(40, h - 72, w - 80, 24), Qt.AlignCenter, sub_txt)

        p.setClipping(False)
        p.setBrush(Qt.NoBrush)
        p.setPen(QPen(QColor(247, 190, 45, 115), 1.3))
        p.drawRoundedRect(rect.adjusted(0.7, 0.7, -0.7, -0.7), 20, 20)
        p.end()


class LoginDialog(QDialog):
    def __init__(self, first_run=False, parent=None, preloaded_users=None,
                 on_splash_handoff=None, on_authenticated=None):
        super().__init__(parent)
        self.first_run = first_run
        self.user = None
        self._busy = False
        self._handoff_active = False
        self._worker = None
        self._pw_visible = False
        self._shown_once = False
        self._anims = []
        self._on_splash_handoff = on_splash_handoff
        self._on_authenticated = on_authenticated
        self._selected_username = None
        self._use_chips = False
        self._chip_group = None

        icon_path = _resource_path("assets/ShopTill.ico")
        if icon_path.is_file():
            self.setWindowIcon(QIcon(str(icon_path)))
        self.setMinimumSize(980, 620)

        self.setStyleSheet("""
            QDialog { background:#06291e; }
            QFrame#loginCard { background:#ffffff; border-radius:20px; border:0; }
            QFrame#brandPanel { background:transparent; border:0; }
            QLabel#brandTitle { color:#ffffff; font-size:32px; font-weight:800; }
            QLabel#brandSubCaps { color:#f7be2d; font-size:10px; font-weight:700; letter-spacing:2px; }
            QLabel#brandTag { color:#d2e8de; font-size:13px; }
            QLabel#brandFeatText { color:#eef7f2; font-size:12.5px; font-weight:500; }
            QFrame#featPill {
                background:rgba(255, 255, 255, 16);
                border:1px solid rgba(255, 255, 255, 28);
                border-radius:10px;
            }
            QLabel#brandCredit { color:#e2f0e9; font-size:11.5px; font-weight:600; }
            QLabel#stepPill {
                background:#eaf4ef; color:#0f5c43; border:1px solid #c6ddd1;
                border-radius:10px; padding:4px 10px; font-size:10.5px; font-weight:800;
                letter-spacing:1px;
            }
            QLabel#formTitle { color:#0d3023; font-size:27px; font-weight:800; }
            QLabel#muted { color:#5a7267; font-size:13px; }
            QLabel#fieldLabel { color:#163a2b; font-size:12.5px; font-weight:700; }
            QLabel#warnLabel { color:#b45309; font-size:12px; }
            QLabel#capsLabel {
                background:#fff7ed; color:#9a3412; border:1px solid #fed7aa;
                border-radius:7px; padding:4px 9px; font-size:11.5px; font-weight:600;
            }
            QLabel#strengthLabel { color:#5a7267; font-size:11.5px; font-weight:600; }
            QLabel#errorBanner {
                background:#fef2f2; color:#991b1b; border:1px solid #fecaca;
                border-radius:9px; padding:8px 12px; font-size:12.5px; font-weight:500;
            }
            QLineEdit, QComboBox {
                color:#10291e; background:#f7faf8; border:1.2px solid #bed0c7;
                border-radius:10px; padding:10px 13px; min-height:22px; font-size:14px;
            }
            QLineEdit:hover, QComboBox:hover { border-color:#88a898; }
            QLineEdit:focus, QComboBox:focus {
                background:#ffffff; border:2px solid #0f5c43; padding:9px 12px;
            }
            QLineEdit:disabled, QComboBox:disabled { background:#eef2f0; color:#778b81; }
            QComboBox QAbstractItemView {
                color:#142d22; background:#ffffff; selection-background-color:#d9eee3;
                selection-color:#10291d; outline:0; padding:4px;
            }
            QPushButton#userChip {
                background:#f3f8f5; color:#153627; border:1.3px solid #c6d8cf;
                border-radius:11px; padding:8px 12px; font-size:13px; font-weight:700;
                text-align:left;
            }
            QPushButton#userChip:hover { background:#e4f1ea; border-color:#0f5c43; }
            QPushButton#userChip:checked {
                background:#0f5c43; color:#ffffff; border:1.5px solid #0f5c43;
            }
            QPushButton#userChip:disabled { background:#eef2f0; color:#809389; border-color:#d4dfda; }
            QPushButton#langBtn {
                background:#eff5f2; color:#0f5c43; border:1px solid #c4d8cd;
                border-radius:14px; padding:5px 13px; font-size:12px; font-weight:700;
            }
            QPushButton#langBtn:hover { background:#dcece3; }
            QPushButton#exitBtn {
                background:transparent; color:#5a7066; border:0;
                padding:6px 12px; font-size:12.5px; font-weight:600;
            }
            QPushButton#exitBtn:hover { color:#0e2a1f; text-decoration:underline; }
        """)

        if preloaded_users is not None:
            self._active_users = list(preloaded_users)
        elif not first_run:
            try:
                self._active_users = db.query(
                    "SELECT username, role FROM app_users WHERE is_active=1 ORDER BY username"
                )
            except Exception:
                self._active_users = []
        else:
            self._active_users = []

        self._outer = QVBoxLayout(self)
        self._outer.setContentsMargins(32, 28, 32, 28)
        self._outer.addStretch(1)

        self._center_row = QHBoxLayout()
        self._center_row.addStretch(1)

        self.card = QFrame()
        self.card.setObjectName("loginCard")
        self.card.setFixedWidth(910)
        self.card.setMinimumHeight(560)
        shadow = QGraphicsDropShadowEffect(self.card)
        shadow.setBlurRadius(48)
        shadow.setOffset(0, 18)
        shadow.setColor(QColor(2, 16, 11, 130))
        self.card.setGraphicsEffect(shadow)

        card_lay = QHBoxLayout(self.card)
        card_lay.setContentsMargins(0, 0, 0, 0)
        card_lay.setSpacing(0)

        # ---- Left animated emerald brand panel ----
        self._brand = _AnimatedBrandPanel(_resource_path("assets/ShopTill.png"))
        self._brand.setFixedWidth(350)
        brand_lay = QVBoxLayout(self._brand)
        brand_lay.setContentsMargins(32, 210, 32, 28)
        brand_lay.setSpacing(6)

        self._brand_title = QLabel("Dokaan")
        self._brand_title.setObjectName("brandTitle")
        self._brand_title.setAlignment(Qt.AlignCenter)
        brand_lay.addWidget(self._brand_title)

        self._brand_subcaps = QLabel("SMART STOCK & BILLING")
        self._brand_subcaps.setObjectName("brandSubCaps")
        self._brand_subcaps.setAlignment(Qt.AlignCenter)
        brand_lay.addWidget(self._brand_subcaps)

        self._brand_tag = QLabel()
        self._brand_tag.setObjectName("brandTag")
        self._brand_tag.setAlignment(Qt.AlignCenter)
        self._brand_tag.setWordWrap(True)
        brand_lay.addWidget(self._brand_tag)
        brand_lay.addSpacing(18)

        self._bullets = []
        for kind in ("bolt", "pulse", "shield"):
            pill = QFrame()
            pill.setObjectName("featPill")
            pl = QHBoxLayout(pill)
            pl.setContentsMargins(12, 8, 12, 8)
            pl.setSpacing(10)
            ico = QLabel()
            ico.setFixedSize(20, 20)
            ico.setPixmap(_feature_icon(kind))
            ico.setStyleSheet("background:transparent; border:0;")
            txt = QLabel()
            txt.setObjectName("brandFeatText")
            txt.setStyleSheet("background:transparent; border:0;")
            txt.setWordWrap(True)
            pl.addWidget(ico)
            pl.addWidget(txt, 1)
            brand_lay.addWidget(pill)
            brand_lay.addSpacing(2)
            self._bullets.append(txt)

        brand_lay.addStretch(1)
        self._brand_credit = QLabel()
        self._brand_credit.setObjectName("brandCredit")
        self._brand_credit.setAlignment(Qt.AlignCenter)
        brand_lay.addWidget(self._brand_credit)
        card_lay.addWidget(self._brand)

        # ---- Right form panel ----
        right_shell = QWidget()
        right_shell.setStyleSheet("background:transparent;")
        rs_lay = QVBoxLayout(right_shell)
        rs_lay.setContentsMargins(0, 0, 0, 0)
        rs_lay.setSpacing(0)

        self._progress_strip = _CardProgressStrip(right_shell)
        rs_lay.addWidget(self._progress_strip)

        self._right = QWidget()
        self._right_lay = QVBoxLayout(self._right)
        self._right_lay.setContentsMargins(46, 22, 46, 26)
        self._right_lay.setSpacing(6)

        top_bar = QHBoxLayout()
        self._step_pill = QLabel()
        self._step_pill.setObjectName("stepPill")
        top_bar.addWidget(self._step_pill)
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
            chip_grid.setHorizontalSpacing(9)
            chip_grid.setVerticalSpacing(9)
            for idx, row in enumerate(self._active_users):
                uname = row["username"]
                btn = QPushButton()
                btn.setObjectName("userChip")
                btn.setCheckable(True)
                btn.setAutoDefault(False)
                btn.setDefault(False)
                btn.setCursor(Qt.PointingHandCursor)
                btn.setMinimumHeight(46)
                btn.setIcon(QIcon(_avatar_pixmap(uname, row["role"], 30)))
                btn.setIconSize(QSize(28, 28))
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

        # Advisory password strength meter (shown only on first_run)
        self._strength_row = QWidget(self)
        s_lay = QHBoxLayout(self._strength_row)
        s_lay.setContentsMargins(0, 2, 0, 2)
        s_lay.setSpacing(6)
        self._strength_segs = []
        for _ in range(4):
            seg = QFrame()
            seg.setFixedHeight(4)
            seg.setStyleSheet("background:#dfe8e3; border-radius:2px;")
            s_lay.addWidget(seg, 1)
            self._strength_segs.append(seg)
        self._strength_lbl = QLabel("")
        self._strength_lbl.setObjectName("strengthLabel")
        s_lay.addWidget(self._strength_lbl)
        self._strength_row.hide()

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
            self._right_lay.addWidget(self._strength_row)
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
        self._submit_btn = _LoadingButton()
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
        rs_lay.addWidget(self._right, 1)
        card_lay.addWidget(right_shell, 1)

        self._welcome_overlay = _WelcomeOverlay(self.card, _resource_path("assets/ShopTill.png"))
        self.card.installEventFilter(self)

        self._center_row.addWidget(self.card)
        self._center_row.addStretch(1)
        self._outer.addLayout(self._center_row)
        self._outer.addStretch(1)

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

    def eventFilter(self, obj, event):
        if obj is self.card and event.type() == QEvent.Resize and self._welcome_overlay.isVisible():
            self._welcome_overlay.setGeometry(self.card.rect())
        return super().eventFilter(obj, event)

    def paintEvent(self, _event):
        """Atmospheric dark-emerald backdrop matching the Splash & App Reveal curtain."""
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing, True)
        w, h = float(self.width()), float(self.height())

        bg = QLinearGradient(0, 0, w, h)
        bg.setColorAt(0.0, QColor("#0a4532"))
        bg.setColorAt(0.45, QColor("#073123"))
        bg.setColorAt(1.0, QColor("#041b13"))
        p.fillRect(self.rect(), bg)

        rg1 = QRadialGradient(QPointF(w * 0.14, h * 0.18), max(w, h) * 0.42)
        rg1.setColorAt(0.0, QColor(16, 185, 129, 44))
        rg1.setColorAt(1.0, QColor(16, 185, 129, 0))
        p.fillRect(self.rect(), rg1)

        rg2 = QRadialGradient(QPointF(w * 0.88, h * 0.84), max(w, h) * 0.40)
        rg2.setColorAt(0.0, QColor(247, 190, 45, 42))
        rg2.setColorAt(1.0, QColor(247, 190, 45, 0))
        p.fillRect(self.rect(), rg2)

        p.setPen(QPen(QColor(255, 255, 255, 9), 1.0))
        step = 64
        for x in range(0, int(w) + step, step):
            p.drawLine(x, 0, x - 90, int(h))
        p.end()

    def _keep_anim(self, anim):
        self._anims.append(anim)
        anim.finished.connect(lambda a=anim: self._anims.remove(a) if a in self._anims else None)

    def _apply_texts(self):
        L = strings.t
        bn = strings.LANG == 1
        self.setWindowTitle("Dokaan — " + (L("login_create") if self.first_run else L("login_welcome")))
        # Dynamic label avoids the import-time toggle bug in strings.py
        self._lang_btn.setText("English" if bn else "বাংলা")
        self._step_pill.setText(
            ("প্রাথমিক সেটআপ" if self.first_run else "সাইন ইন")
            if bn
            else ("INITIAL SETUP" if self.first_run else "SIGN IN")
        )
        self._brand_tag.setText(L("login_start_hint"))
        self._brand_credit.setText(L("login_developed"))

        bullet_texts = (
            ["দ্রুত বারকোড বিলিং ও রিসিট", "রিয়েল-টাইম লো-স্টক সতর্কতা", "এনক্রিপ্টেড লোকাল ব্যাকআপ"]
            if bn
            else ["Fast barcode billing & receipts", "Real-time low-stock alerts", "Encrypted local backups"]
        )
        for lbl, txt in zip(self._bullets, bullet_texts):
            lbl.setText(txt)

        self._heading.setText(L("login_create") if self.first_run else L("login_welcome"))
        self._subtitle.setText(L("login_subtitle"))
        self._user_lbl.setText(L("login_username") if self.first_run else L("login_choose"))
        self._pw_lbl.setText(L("login_password"))
        self.password.setPlaceholderText(
            ("অন্তত ৩ অক্ষরের পাসওয়ার্ড" if bn else f"Minimum {MIN_PASSWORD_LEN} characters")
            if self.first_run
            else L("login_password_hint")
        )
        self._confirm_lbl.setText(L("login_confirm"))
        self._caps_lbl.setText("⚠  Caps Lock চালু আছে" if bn else "⚠  Caps Lock is ON")
        if self._use_chips and self._chip_group:
            for btn in self._chip_group.buttons():
                uname = btn.property("username")
                role = btn.property("role")
                role_txt = ("অ্যাডমিন" if role == "admin" else "কর্মী") if bn else ("Admin" if role == "admin" else "Staff")
                btn.setText(f"{uname}\n{role_txt}")
        elif not self.first_run and isinstance(self.username, QComboBox):
            if self.username.count() > 0 and self.username.itemData(0) is None:
                self.username.setItemText(0, L("login_pick"))

        if not self._busy:
            self._submit_btn.setText(L("login_create") if self.first_run else L("login_signin"))
        self._exit_btn.setText(L("cancel"))
        if self.first_run:
            self.check_username(self.username.text())
            self._update_strength_meter()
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

    def _update_strength_meter(self):
        if not self.first_run:
            return
        pw = self.password.text()
        if not pw:
            self._strength_row.hide()
            return
        bn = strings.LANG == 1
        if len(pw) < MIN_PASSWORD_LEN or len(pw.strip()) < MIN_PASSWORD_LEN:
            active_color = "#dc2626"
            for seg in self._strength_segs:
                seg.setStyleSheet("background:#fecaca; border-radius:2px;")
            self._strength_lbl.setStyleSheet(f"color:{active_color}; font-size:11.5px; font-weight:700;")
            self._strength_lbl.setText(
                "অন্তত ৩ অক্ষর প্রয়োজন" if bn else f"Min {MIN_PASSWORD_LEN} characters"
            )
            self._strength_row.show()
            return
        score = _password_strength(pw)
        colors = ("#dfe8e3", "#ef4444", "#f59e0b", "#10b981", "#0f5c43")
        labels = (
            ("", "দুর্বল", "মাঝারি", "ভালো", "শক্তিশালী")
            if bn
            else ("", "Weak", "Fair", "Good", "Strong")
        )
        active_color = colors[score]
        for idx, seg in enumerate(self._strength_segs):
            col = active_color if idx < score else "#dfe8e3"
            seg.setStyleSheet(f"background:{col}; border-radius:2px;")
        self._strength_lbl.setStyleSheet(f"color:{active_color}; font-size:11.5px; font-weight:700;")
        self._strength_lbl.setText(labels[score])
        self._strength_row.show()

    def _on_password_typing(self, _text):
        self._clear_error()
        self._caps_lbl.setVisible(_caps_lock_on())
        if self.first_run:
            self._update_strength_meter()
            self._on_confirm_typing()

    def _on_confirm_typing(self, _text=None):
        if not self.first_run or not self.confirm.text():
            self._match_lbl.hide()
            return
        if self.password.text() == self.confirm.text():
            self._match_lbl.setStyleSheet("color:#0f5c43; font-size:12px; font-weight:700;")
            self._match_lbl.setText("✓  পাসওয়ার্ড মিলেছে" if strings.LANG == 1 else "✓  Passwords match")
        else:
            self._match_lbl.setStyleSheet("color:#b45309; font-size:12px; font-weight:600;")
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
        self._progress_strip.set_mode("error")
        self._shake_card()

    def _clear_error(self):
        self._error_banner.hide()

    def _shake_card(self):
        anim = QVariantAnimation(self)
        anim.setDuration(300)
        anim.setStartValue(0.0)
        anim.setEndValue(1.0)
        offsets = [0, -11, 11, -8, 8, -4, 4, 0]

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
        bn = strings.LANG == 1
        self._exit_btn.setEnabled(not busy)
        self._lang_btn.setEnabled(not busy)
        self.password.setEnabled(not busy)
        self.confirm.setEnabled(not busy)
        self.username.setEnabled(not busy)
        if busy:
            lbl = (
                ("অ্যাকাউন্ট তৈরি হচ্ছে" if self.first_run else "যাচাই হচ্ছে")
                if bn
                else ("Creating account" if self.first_run else "Verifying credentials")
            )
            self._submit_btn.set_loading(True, lbl)
            self._progress_strip.set_mode("busy")
        else:
            self._submit_btn.set_loading(False)
            self._apply_texts()

    def play_card_rise(self):
        """Animate the window fade-in and floating card rise smoothly."""
        fade = QPropertyAnimation(self, b"windowOpacity", self)
        fade.setDuration(320)
        fade.setStartValue(self.windowOpacity())
        fade.setEndValue(1.0)
        fade.setEasingCurve(QEasingCurve.OutCubic)

        rise = QVariantAnimation(self)
        rise.setDuration(400)
        rise.setStartValue(26)
        rise.setEndValue(0)
        rise.setEasingCurve(QEasingCurve.OutCubic)
        rise.valueChanged.connect(
            lambda dy: self._outer.setContentsMargins(32, 28 + int(dy), 32, max(8, 28 - int(dy)))
        )
        rise.finished.connect(lambda: self._outer.setContentsMargins(32, 28, 32, 28))

        form_slide = QVariantAnimation(self)
        form_slide.setDuration(420)
        form_slide.setStartValue(18)
        form_slide.setEndValue(0)
        form_slide.setEasingCurve(QEasingCurve.OutCubic)
        form_slide.valueChanged.connect(
            lambda dy: self._right_lay.setContentsMargins(46, 22 + int(dy), 46, max(12, 26 - int(dy)))
        )
        form_slide.finished.connect(lambda: self._right_lay.setContentsMargins(46, 22, 46, 26))

        self._keep_anim(fade)
        self._keep_anim(rise)
        self._keep_anim(form_slide)
        fade.start()
        rise.start()
        form_slide.start()

    def showEvent(self, event):
        super().showEvent(event)
        if not self._shown_once:
            self._shown_once = True
            self._caps_lbl.setVisible(_caps_lock_on())
            if self._on_splash_handoff is not None:
                cb, self._on_splash_handoff = self._on_splash_handoff, None
                QTimer.singleShot(0, lambda: cb(self))
            else:
                self.play_card_rise()

    def _stop_all_animations(self):
        self._brand.stop()
        self._progress_strip.stop()
        self._submit_btn.stop()
        self._welcome_overlay.stop()
        for anim in list(self._anims):
            anim.stop()
        self._anims.clear()

    def closeEvent(self, event):
        if self._busy or self._handoff_active:
            event.ignore()
            return
        self._stop_all_animations()
        super().closeEvent(event)

    def reject(self):
        if self._busy or self._handoff_active:
            return
        self._stop_all_animations()
        super().reject()

    def _fade_accept(self):
        fade = QPropertyAnimation(self, b"windowOpacity", self)
        fade.setDuration(200)
        fade.setStartValue(self.windowOpacity())
        fade.setEndValue(0.0)
        fade.setEasingCurve(QEasingCurve.InCubic)
        fade.finished.connect(lambda: (self._stop_all_animations(), self.accept()))
        self._keep_anim(fade)
        fade.start()

    def submit(self):
        if self._busy or self._handoff_active:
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
            pw = self.password.text()
            if len(pw) < MIN_PASSWORD_LEN or len(pw.strip()) < MIN_PASSWORD_LEN:
                self._show_error(
                    f"Password must be at least {MIN_PASSWORD_LEN} characters long."
                    if not bn else "পাসওয়ার্ড অন্তত ৩ অক্ষরের হতে হবে।"
                )
                self.password.setFocus()
                return
            if pw != self.confirm.text():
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
        self._busy = False
        self._handoff_active = True
        self.user = user
        self._progress_strip.set_mode("success")
        self._submit_btn.stop()

        def _after_welcome():
            cb = self._on_authenticated
            self._on_authenticated = None
            if cb is not None:
                try:
                    cb(user, self)
                except Exception:
                    self._handoff_active = False
                    self._stop_all_animations()
                    self.reject()
                    raise
                self._handoff_active = False
                self._stop_all_animations()
                self.accept()
            else:
                self._handoff_active = False
                self._fade_accept()

        self._welcome_overlay.play(
            user["username"], user["role"], strings.LANG == 1,
            _after_welcome, first_run=self.first_run
        )

    def _on_auth_fail(self, message):
        if self._worker is not None:
            self._worker.wait()
            self._worker = None
        self._set_busy(False)
        self._show_error(message)
        self.password.selectAll()
        self.password.setFocus()


def login(parent=None, preloaded_users=None, first_run=None,
          on_splash_handoff=None, on_authenticated=None):
    first = (not has_users()) if first_run is None else bool(first_run)
    dialog = LoginDialog(
        first,
        parent,
        preloaded_users=preloaded_users,
        on_splash_handoff=on_splash_handoff,
        on_authenticated=on_authenticated,
    )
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
        self.new.setPlaceholderText("অন্তত ৩ অক্ষর" if strings.LANG == 1 else f"Minimum {MIN_PASSWORD_LEN} characters")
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
            validate_password(self.new.text())
            if self.new.text() != self.confirm.text():
                raise ValueError("New passwords do not match." if strings.LANG == 0 else "নতুন পাসওয়ার্ড মেলেনি।")
            salt, digest = _password_hash(self.new.text())
            db.execute("UPDATE app_users SET password_salt=%s,password_hash=%s WHERE user_id=%s", (salt, digest, self.user["user_id"]))
            db.audit(self.user["user_id"], "password_changed", "")
            QMessageBox.information(self, "Dokaan", "Password changed successfully.")
            self.accept()
        except Exception as exc:
            import logging
            logging.getLogger("Dokaan").exception("Authentication or account operation failed")
            QMessageBox.warning(self, "Dokaan", str(exc))


class UserManager(QDialog):
    def __init__(self, current_user, parent=None):
        super().__init__(parent)
        self.current_user = current_user
        self.setWindowTitle("Dokaan — User accounts")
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
        pw.setPlaceholderText("অন্তত ৩ অক্ষর" if strings.LANG == 1 else f"Minimum {MIN_PASSWORD_LEN} characters")
        role = QComboBox(); role.addItem("Employee", "employee"); role.addItem("Administrator", "admin")
        f.addRow("Username", name); f.addRow("Temporary password", pw); f.addRow("Role", role)
        buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        buttons.accepted.connect(d.accept); buttons.rejected.connect(d.reject); f.addRow(buttons)
        if d.exec() == QDialog.Accepted:
            try:
                create_user(name.text(), pw.text(), role.currentData(), self.current_user["user_id"])
                self.reload()
            except Exception as exc:
                QMessageBox.warning(self, "Dokaan", str(exc))

    def reset_password(self):
        r = self.table.currentRow()
        if r < 0:
            return
        uid = int(self.table.item(r, 3).text())
        if uid == self.current_user["user_id"]:
            QMessageBox.information(self, "Dokaan", "Use Change password for your own account.")
            return
        prompt = (
            "অস্থায়ী পাসওয়ার্ড (অন্তত ৩ অক্ষর):"
            if strings.LANG == 1
            else f"Temporary password (minimum {MIN_PASSWORD_LEN} characters):"
        )
        password, ok = QInputDialog.getText(self, "Reset password", prompt, QLineEdit.Password)
        if not ok:
            return
        try:
            validate_password(password)
            salt, digest = _password_hash(password)
            db.execute("UPDATE app_users SET password_salt=%s,password_hash=%s WHERE user_id=%s", (salt, digest, uid))
            db.audit(self.current_user["user_id"], "password_reset", f"user_id={uid}")
            QMessageBox.information(self, "Dokaan", "Password reset. Give the temporary password to the employee securely.")
        except Exception as exc:
            import logging
            logging.getLogger("Dokaan").exception("Authentication or account operation failed")
            QMessageBox.warning(self, "Dokaan", str(exc))

    def toggle_selected(self):
        r = self.table.currentRow()
        if r < 0:
            return
        uid = int(self.table.item(r, 3).text())
        if uid == self.current_user["user_id"]:
            QMessageBox.warning(self, "Dokaan", "You cannot disable your own active session.")
            return
        active = self.table.item(r, 2).text() == "Yes"
        if active and self.table.item(r, 1).text() == "admin":
            admins = db.query("SELECT COUNT(*) AS n FROM app_users WHERE role='admin' AND is_active=1")[0]["n"]
            if admins <= 1:
                QMessageBox.warning(self, "Dokaan", "At least one active administrator must remain.")
                return
        db.execute("UPDATE app_users SET is_active=%s WHERE user_id=%s", (0 if active else 1, uid))
        db.audit(self.current_user["user_id"], "user_status_changed", f"user_id={uid}; active={not active}")
        self.reload()


class _BackupPasswordDialog(QDialog):
    """Collect and confirm a backup encryption password with min-length validation."""

    def __init__(self, parent=None):
        super().__init__(parent)
        bn = strings.LANG == 1
        self.setWindowTitle("ব্যাকআপ এনক্রিপ্ট করুন" if bn else "Encrypt backup")
        self.setMinimumWidth(400)
        self.password = ""
        self.include_users = True

        lay = QVBoxLayout(self)
        lay.setSpacing(10)

        hint = QLabel(
            "এই পাসওয়ার্ডটি আলাদা করে নিরাপদে রাখুন; এটি হারিয়ে গেলে ব্যাকআপ খোলা যাবে না।"
            if bn
            else "Keep this password safe separately; the backup cannot be recovered without it."
        )
        hint.setWordWrap(True)
        lay.addWidget(hint)

        form = QFormLayout()
        self.pw_edit = QLineEdit()
        self.pw_edit.setEchoMode(QLineEdit.Password)
        self.pw_edit.setMaxLength(256)
        self.pw_edit.setPlaceholderText(
            "অন্তত ৩ অক্ষর" if bn else f"Minimum {MIN_PASSWORD_LEN} characters"
        )
        self.confirm_edit = QLineEdit()
        self.confirm_edit.setEchoMode(QLineEdit.Password)
        self.confirm_edit.setMaxLength(256)

        self._revealed = False
        self._eye_action = self.pw_edit.addAction(_eye_icon(False), QLineEdit.TrailingPosition)
        self._eye_action.triggered.connect(self._toggle_eye)

        form.addRow("ব্যাকআপের পাসওয়ার্ড" if bn else "Backup password", self.pw_edit)
        form.addRow("পাসওয়ার্ড নিশ্চিত করুন" if bn else "Confirm password", self.confirm_edit)
        lay.addLayout(form)

        self.users_chk = QCheckBox(
            "ইউজার অ্যাকাউন্ট ও অ্যাক্টিভিটি লগ সহ (পূর্ণ ব্যাকআপ)"
            if bn
            else "Include user accounts & audit log (full backup)"
        )
        self.users_chk.setChecked(True)
        lay.addWidget(self.users_chk)

        self.err_lbl = QLabel("")
        self.err_lbl.setStyleSheet("color:#b91c1c; font-weight:600;")
        self.err_lbl.setWordWrap(True)
        self.err_lbl.hide()
        lay.addWidget(self.err_lbl)

        buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        buttons.accepted.connect(self._submit)
        buttons.rejected.connect(self.reject)
        lay.addWidget(buttons)

    def _toggle_eye(self):
        self._revealed = not self._revealed
        mode = QLineEdit.Normal if self._revealed else QLineEdit.Password
        self.pw_edit.setEchoMode(mode)
        self.confirm_edit.setEchoMode(mode)
        self._eye_action.setIcon(_eye_icon(self._revealed))

    def _submit(self):
        bn = strings.LANG == 1
        pw = self.pw_edit.text()
        try:
            validate_password(pw)
        except ValueError as exc:
            self.err_lbl.setText(str(exc))
            self.err_lbl.show()
            self.pw_edit.setFocus()
            return
        if pw != self.confirm_edit.text():
            self.err_lbl.setText("পাসওয়ার্ড মেলেনি।" if bn else "Passwords do not match.")
            self.err_lbl.show()
            self.confirm_edit.setFocus()
            return
        self.password = pw
        self.include_users = self.users_chk.isChecked()
        self.accept()


def _create_rollback_backup(password):
    """Save an encrypted safety copy of the current DB before restore overwrites it."""
    stamp = time.strftime("%Y%m%d-%H%M%S")
    rollback_path = db.APP_DATA / "backups" / f"pre-restore-{stamp}.stbak"
    blob = backup.make_backup(password, include_users=True, _enforce_min_len=False)
    backup.write_backup_file(rollback_path, blob)
    return rollback_path


def backup_database(parent=None):
    bn = strings.LANG == 1
    path, _ = QFileDialog.getSaveFileName(
        parent,
        "এনক্রিপ্টেড ডাটাবেস ব্যাকআপ সেভ করুন" if bn else "Save encrypted database backup",
        "Dokaan-backup.stbak",
        "Encrypted Dokaan backup (*.stbak)",
    )
    if not path:
        return
    if not Path(path).suffix:
        path = f"{path}.stbak"

    dlg = _BackupPasswordDialog(parent)
    if dlg.exec() != QDialog.Accepted:
        return

    QApplication.setOverrideCursor(Qt.WaitCursor)
    try:
        blob = backup.make_backup(dlg.password, include_users=dlg.include_users)
        saved = backup.write_backup_file(path, blob)
    finally:
        QApplication.restoreOverrideCursor()

    actor_id = parent.user["user_id"] if parent is not None and hasattr(parent, "user") else None
    mode = "full" if dlg.include_users else "shop_only"
    db.audit(actor_id, "database_backup", f"file={saved.name}; mode={mode}")
    QMessageBox.information(
        parent,
        "Dokaan",
        (
            f"এনক্রিপ্টেড ব্যাকআপ সম্পন্ন হয়েছে:\n{saved}\n\n"
            "ব্যাকআপ পাসওয়ার্ড আলাদা করে নিরাপদে রাখুন; এটি পুনরুদ্ধার করা যাবে না।"
            if bn
            else (
                f"Encrypted backup completed:\n{saved}\n\n"
                "Keep the backup password separately; it cannot be recovered."
            )
        ),
    )


def restore_database(parent=None):
    bn = strings.LANG == 1
    path, _ = QFileDialog.getOpenFileName(
        parent,
        "এনক্রিপ্টেড ডাটাবেস ব্যাকআপ রিস্টোর করুন" if bn else "Restore encrypted database backup",
        "",
        "Encrypted Dokaan backup (*.stbak);;All files (*)",
    )
    if not path:
        return
    answer = QMessageBox.warning(
        parent,
        "ডাটাবেস রিস্টোর" if bn else "Restore database",
        (
            "এতে বর্তমান ডাটাবেসের তথ্য ব্যাকআপের তথ্য দিয়ে প্রতিস্থাপিত হবে। "
            "রিস্টোরের আগে একটি স্বয়ংক্রিয় রোলব্যাক ব্যাকআপ সেভ করা হবে। চালিয়ে যেতে চান?"
            if bn
            else (
                "This will replace current data in the database with the backup. "
                "An automatic rollback backup will be saved first. Continue?"
            )
        ),
        QMessageBox.Yes | QMessageBox.Cancel,
        QMessageBox.Cancel,
    )
    if answer != QMessageBox.Yes:
        return
    password, ok = QInputDialog.getText(
        parent,
        "ব্যাকআপ ডিক্রিপ্ট করুন" if bn else "Decrypt backup",
        "ব্যাকআপের পাসওয়ার্ড:" if bn else "Backup encryption password:",
        QLineEdit.Password,
    )
    if not ok or not password:
        return

    raw = Path(path).read_bytes()
    QApplication.setOverrideCursor(Qt.WaitCursor)
    try:
        # Decrypt and validate BEFORE writing a rollback copy or touching any DB row.
        data = backup.read_backup(raw, password)
        rollback_path = _create_rollback_backup(password)
        restored_tables = backup.restore(data)
    finally:
        QApplication.restoreOverrideCursor()

    actor_id = parent.user["user_id"] if parent is not None and hasattr(parent, "user") else None
    db.audit(actor_id, "database_restore", f"file={Path(path).name}; tables={','.join(restored_tables)}")
    QMessageBox.information(
        parent,
        "Dokaan",
        (
            "ডাটাবেস রিস্টোর সম্পন্ন হয়েছে।\n"
            f"আগের ডাটার রোলব্যাক ব্যাকআপ (একই পাসওয়ার্ডে):\n{rollback_path}\n\n"
            "তথ্য রিফ্রেশ না হলে Dokaan পুনরায় চালু করুন।"
            if bn
            else (
                "Database restore completed.\n"
                f"Automatic rollback backup (same password):\n{rollback_path}\n\n"
                "Restart Dokaan if data does not refresh."
            )
        ),
    )

class AuditViewer(QDialog):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Dokaan — Security audit log")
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
