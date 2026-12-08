
import os

from PySide6.QtCore import QRectF, Qt, Signal
from PySide6.QtGui import (QColor, QFont, QFontMetrics, QLinearGradient, QPainter, QPen, QPixmap)
from PySide6.QtWidgets import QWidget

from .i18n import nt, tr
from .scanner import display_name
from .theme import T, bus, col, human

HUES = [218, 262, 168, 28, 338, 192, 96, 48, 300, 8]


def tile_color(idx, kind="dir") -> QColor:
    if kind in ("small", "other"):
        return QColor("#3a4256") if T["dark"] else QColor("#aab2c6")
    h = HUES[idx % len(HUES)] / 360
    return QColor.fromHslF(h, 0.52, 0.40) if T["dark"] else QColor.fromHslF(h, 0.62, 0.56)


def squarify(items, x, y, w, h):

    total = sum(s for s, _ in items)
    if total <= 0 or w <= 0 or h <= 0:
        return []
    k = w * h / total
    areas = [(s * k, p) for s, p in items]
    out, row = [], []
    rx, ry, rw, rh = x, y, w, h

    def worst(r, side):
        s = sum(a for a, _ in r)
        return max(side * side * max(a for a, _ in r) / (s * s),
                   s * s / (side * side * min(a for a, _ in r)))

    def flush():
        nonlocal rx, ry, rw, rh, row
        if not row:
            return
        s = sum(a for a, _ in row)
        if rw >= rh:
            cw = s / rh
            cy = ry
            for a, p in row:
                ch = a / cw
                out.append(((rx, cy, cw, ch), p))
                cy += ch
            rx += cw
            rw -= cw
        else:
            ch = s / rw
            cx = rx
            for a, p in row:
                cw = a / ch
                out.append(((cx, ry, cw, ch), p))
                cx += cw
            ry += ch
            rh -= ch
        row = []

    i = 0
    while i < len(areas):
        side = min(rw, rh)
        if side <= 0:
            break
        cand = row + [areas[i]]
        if not row or worst(cand, side) <= worst(row, side):
            row = cand
            i += 1
        else:
            flush()
    flush()
    return out


class Treemap(QWidget):
    selected = Signal(object)
    activated = Signal(object)
    context = Signal(object, object)

    def __init__(self):
        super().__init__()
        self.setMouseTracking(True)
        self.setMinimumSize(300, 240)
        self.node = self.sel = self.hover = None
        self.tiles, self.rects, self._cache = [], {}, None
        bus.theme_changed.connect(self.invalidate)

    def set_node(self, node):
        self.node, self.sel, self.hover = node, None, None
        self.invalidate()

    def set_selected(self, node):
        self.sel = node
        self.update()

    def invalidate(self, *_):
        self._cache = None
        self.update()

    def resizeEvent(self, e):
        self.invalidate()


    def _layout(self):
        self.tiles, self.rects = [], {}
        n = self.node
        if not n or not n.children:
            return
        items = [(c.size, (i, c)) for i, c in enumerate(n.children) if c.size > 0]
        for (x, y, w, h), (i, c) in squarify(items, 0, 0, self.width(), self.height()):
            r = QRectF(x, y, w, h).adjusted(1.5, 1.5, -1.5, -1.5)
            if r.width() < 3 or r.height() < 3:
                continue
            self.tiles.append((r, c, 0, i))
            self.rects[id(c)] = r
            if c.kind == "dir" and c.children and r.width() > 100 and r.height() > 64:
                inner = r.adjusted(5, 24, -5, -5)
                sub = [(k.size, (j, k)) for j, k in enumerate(c.children) if k.size > 0]
                for (x2, y2, w2, h2), (j, k) in squarify(sub, inner.x(), inner.y(), inner.width(), inner.height()):
                    r2 = QRectF(x2, y2, w2, h2).adjusted(1, 1, -1, -1)
                    if r2.width() >= 4 and r2.height() >= 4:
                        self.tiles.append((r2, k, 1, i))
                        self.rects[id(k)] = r2

    def _render(self):
        dpr = self.devicePixelRatioF()
        pm = QPixmap(int(self.width() * dpr), int(self.height() * dpr))
        pm.setDevicePixelRatio(dpr)
        pm.fill(Qt.transparent)
        p = QPainter(pm)
        p.setRenderHint(QPainter.Antialiasing)
        self._layout()
        f = QFont(self.font())
        for r, node, level, idx in self.tiles:
            base = tile_color(idx, node.kind)
            p.setPen(Qt.NoPen)
            if level == 0:
                g = QLinearGradient(r.topLeft(), r.bottomLeft())
                g.setColorAt(0, base.lighter(114))
                g.setColorAt(1, base.darker(112))
                p.setBrush(g)
                p.drawRoundedRect(r, 9, 9)
            else:
                lt = base.lightnessF() + (0.10 if T["dark"] else -0.09)
                p.setBrush(QColor.fromHslF(max(base.hslHueF(), 0), base.hslSaturationF(),
                                           min(max(lt, 0.05), 0.95)))
                p.drawRoundedRect(r, 5, 5)
            self._label(p, f, r, node, level)
        p.end()
        return pm

    def _label(self, p, f, r, node, level):
        nested = level == 0 and node.kind == "dir" and node.children and r.width() > 100 and r.height() > 64
        name = display_name(node)
        p.setPen(QColor(255, 255, 255, 235))
        if nested:
            f.setPixelSize(12); f.setBold(True); p.setFont(f)
            fm = QFontMetrics(f)
            txt = fm.elidedText(f"{name}  ·  {human(node.size)}", Qt.ElideRight, int(r.width() - 16))
            p.drawText(QRectF(r.x() + 9, r.y() + 3, r.width() - 14, 20), Qt.AlignVCenter | Qt.AlignLeft, txt)
            return
        small = level == 1
        if r.width() < (46 if small else 56) or r.height() < (26 if small else 34):
            return
        f.setPixelSize(10 if small else 12); f.setBold(not small); p.setFont(f)
        fm = QFontMetrics(f)
        p.drawText(QRectF(r.x() + 6, r.y() + 4, r.width() - 10, fm.height() + 2),
                   Qt.AlignLeft | Qt.AlignTop, fm.elidedText(name, Qt.ElideRight, int(r.width() - 12)))
        if r.height() > (40 if small else 46):
            f.setBold(False); p.setFont(f)
            p.setPen(QColor(255, 255, 255, 170))
            p.drawText(QRectF(r.x() + 6, r.y() + 6 + fm.height(), r.width() - 10, fm.height() + 2),
                       Qt.AlignLeft | Qt.AlignTop, human(node.size))


    def tile_at(self, pos):
        for r, node, _l, _i in reversed(self.tiles):
            if r.contains(pos):
                return node
        return None

    def mouseMoveEvent(self, e):
        n = self.tile_at(e.position())
        if n is not self.hover:
            self.hover = n
            self.update()
            if n is None:
                self.setToolTip("")
                self.setCursor(Qt.ArrowCursor)
            else:
                pct = n.size / self.node.size * 100 if self.node and self.node.size else 0
                loc = f"<br><span style='color:{T['muted']}'>{n.path}</span>" if n.path else ""
                files = f" · {nt("files", n.count)}" if n.kind != "file" and n.count else ""
                self.setToolTip(f"<b>{display_name(n)}</b>{loc}<br>{human(n.size)} · {pct:.1f}%{files}")
                self.setCursor(Qt.PointingHandCursor if n.kind == "dir" else Qt.ArrowCursor)

    def leaveEvent(self, _):
        self.hover = None
        self.update()

    def mousePressEvent(self, e):
        n = self.tile_at(e.position())
        if n is None:
            return
        self.sel = n
        self.update()
        self.selected.emit(n)
        if e.button() == Qt.RightButton:
            self.context.emit(n, e.globalPosition().toPoint())

    def mouseDoubleClickEvent(self, e):
        n = self.tile_at(e.position())
        if n is not None:
            self.activated.emit(n)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        if self.node is None or not self.node.children:
            p.setPen(col("muted"))
            msg = tr("Select a disk or folder to analyze") if self.node is None else tr("No large items here")
            p.drawText(self.rect(), Qt.AlignCenter, msg)
            return
        if self._cache is None:
            self._cache = self._render()
        p.drawPixmap(0, 0, self._cache)
        for node, kind in ((self.hover, "h"), (self.sel, "s")):
            r = self.rects.get(id(node)) if node is not None else None
            if r is None:
                continue
            if kind == "h":
                p.setBrush(QColor(255, 255, 255, 26))
                p.setPen(QPen(QColor(255, 255, 255, 200), 1.5))
            else:
                p.setBrush(Qt.NoBrush)
                p.setPen(QPen(col("accent2"), 2.5))
            p.drawRoundedRect(r, 7, 7)
