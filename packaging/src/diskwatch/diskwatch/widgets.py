
from PySide6.QtCore import QEasingCurve, QPointF, QRectF, QSize, Qt, QVariantAnimation
from PySide6.QtGui import (QColor, QFont, QLinearGradient, QPainter, QPainterPath, QPen)
from PySide6.QtWidgets import QAbstractButton, QFrame, QPushButton, QWidget

from .i18n import tr
from .theme import T, bus, col, icon, mix


class DonutGauge(QWidget):


    def __init__(self):
        super().__init__()
        self._v = 0.0
        self._target = 0.0
        self.color_key = "accent"
        self._anim = QVariantAnimation(self)
        self._anim.setDuration(700)
        self._anim.setEasingCurve(QEasingCurve.OutCubic)
        self._anim.valueChanged.connect(self._tick)
        bus.theme_changed.connect(self.update)

    def _tick(self, v):
        self._v = float(v)
        self.update()

    def set_value(self, v, color_key):
        self.color_key = color_key
        if abs(v - self._target) > 0.05:
            self._target = v
            self._anim.stop()
            self._anim.setStartValue(self._v)
            self._anim.setEndValue(float(v))
            self._anim.start()
        else:
            self.update()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        s = min(self.width(), self.height())
        th = max(8, s * 0.11)
        r = QRectF((self.width() - s) / 2 + th / 2, (self.height() - s) / 2 + th / 2, s - th, s - th)
        p.setPen(QPen(col("track"), th, Qt.SolidLine, Qt.RoundCap))
        p.drawArc(r, 0, 360 * 16)
        if self._v > 0.3:
            c = col(self.color_key)
            g = QLinearGradient(r.topLeft(), r.bottomRight())
            g.setColorAt(0, c.lighter(125))
            g.setColorAt(1, c)
            p.setPen(QPen(g, th, Qt.SolidLine, Qt.RoundCap))
            p.drawArc(r, 90 * 16, -int(self._v * 3.6 * 16))
        f = QFont(self.font())
        f.setPixelSize(int(s * 0.22))
        f.setBold(True)
        p.setFont(f)
        p.setPen(col("text"))
        p.drawText(QRectF(r.x(), r.center().y() - s * 0.26, r.width(), s * 0.3), Qt.AlignCenter, f"{self._v:.0f}%")
        f.setPixelSize(int(s * 0.1))
        f.setBold(False)
        p.setFont(f)
        p.setPen(col("muted"))
        p.drawText(QRectF(r.x(), r.center().y() + s * 0.12, r.width(), s * 0.2), Qt.AlignHCenter | Qt.AlignTop, tr("used"))


class Sparkline(QWidget):
    def __init__(self, color="accent", autoscale=False):
        super().__init__()
        self.data, self.color, self.autoscale = [], color, autoscale
        bus.theme_changed.connect(self.update)

    def set_data(self, d):
        self.data = list(d)
        self.update()

    def paintEvent(self, _):
        n = len(self.data)
        if n < 2:
            return
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        w, h, pad = self.width(), self.height(), 3
        lo, hi = (min(self.data), max(self.data)) if self.autoscale else (0, max(self.data))
        if hi - lo <= 0:
            hi = lo + 1
        pts = [QPointF(i * (w - 1) / (n - 1), pad + (h - 2 * pad) * (1 - (v - lo) / (hi - lo)))
               for i, v in enumerate(self.data)]
        path = QPainterPath(pts[0])
        for a, b in zip(pts, pts[1:]):
            mid = (a.x() + b.x()) / 2
            path.cubicTo(mid, a.y(), mid, b.y(), b.x(), b.y())
        fill = QPainterPath(path)
        fill.lineTo(w, h)
        fill.lineTo(0, h)
        fill.closeSubpath()
        c = col(self.color)
        g = QLinearGradient(0, 0, 0, h)
        g.setColorAt(0, QColor(c.red(), c.green(), c.blue(), 90))
        g.setColorAt(1, QColor(c.red(), c.green(), c.blue(), 0))
        p.fillPath(fill, g)
        p.setPen(QPen(c, 2, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
        p.drawPath(path)


class Switch(QAbstractButton):
    def __init__(self, on=False):
        super().__init__()
        self.setCheckable(True)
        self.setChecked(on)
        self.setFixedSize(44, 24)
        self.setCursor(Qt.PointingHandCursor)
        self._x = 1.0 if on else 0.0
        self._anim = QVariantAnimation(self)
        self._anim.setDuration(150)
        self._anim.valueChanged.connect(self._set)
        self.toggled.connect(self._go)

    def _set(self, v):
        self._x = float(v)
        self.update()

    def _go(self, on):
        self._anim.stop()
        self._anim.setStartValue(self._x)
        self._anim.setEndValue(1.0 if on else 0.0)
        self._anim.start()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setPen(Qt.NoPen)
        p.setBrush(mix(QColor(T["track"]), QColor(T["accent"]), self._x))
        p.drawRoundedRect(QRectF(0, 0, 44, 24), 12, 12)
        p.setBrush(QColor("#ffffff"))
        p.drawEllipse(QRectF(3 + 20 * self._x, 3, 18, 18))


class NavButton(QPushButton):
    def __init__(self, icon_name, text):
        super().__init__("  " + text)
        self.setObjectName("nav")
        self.setCheckable(True)
        self.setCursor(Qt.PointingHandCursor)
        self.setIconSize(QSize(20, 20))
        self.icon_name, self.badge = icon_name, 0
        self.toggled.connect(self.refresh)
        bus.theme_changed.connect(self.refresh)
        self.refresh()

    def refresh(self, *_):
        self.setIcon(icon(self.icon_name, T["accent"] if self.isChecked() else T["muted"], 20))

    def paintEvent(self, e):
        super().paintEvent(e)
        if self.badge:
            p = QPainter(self)
            p.setRenderHint(QPainter.Antialiasing)
            r = QRectF(self.width() - 34, (self.height() - 20) / 2, 22, 20)
            p.setPen(Qt.NoPen)
            p.setBrush(col("bad"))
            p.drawRoundedRect(r, 10, 10)
            p.setPen(QColor("#ffffff"))
            f = QFont(self.font())
            f.setPixelSize(11)
            f.setBold(True)
            p.setFont(f)
            p.drawText(r, Qt.AlignCenter, str(min(self.badge, 99)))


class Dot(QWidget):
    def __init__(self, key="ok"):
        super().__init__()
        self.key = key
        self.setFixedSize(10, 10)

    def set_key(self, key):
        self.key = key
        self.update()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setPen(Qt.NoPen)
        p.setBrush(col(self.key))
        p.drawEllipse(self.rect().adjusted(1, 1, -1, -1))


def card(hot=False):
    f = QFrame()
    f.setObjectName("card")
    if hot:
        f.setProperty("hot", True)
    return f
