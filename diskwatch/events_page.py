
import functools
import os
import time

import psutil
from PySide6.QtCore import QRectF, QSize, Qt, Signal
from PySide6.QtGui import QColor, QFont, QFontMetrics, QPainter
from PySide6.QtWidgets import (QButtonGroup, QFrame, QGridLayout, QHBoxLayout, QLabel, QListWidget, QListWidgetItem, QMessageBox,
                               QProgressBar, QPushButton, QScrollArea, QStyle, QStyledItemDelegate, QVBoxLayout, QWidget)

from . import events as E
from .common import ElideLabel, label, open_dir
from .events import Event, store
from .i18n import dur, fmt_dt, fmt_num, nt, tr
from .theme import T, col, human, icon, pix
from .treemap import HUES

AVATAR = [QColor.fromHslF(h / 360, .55, .5) for h in HUES]
SEV_KEY = {"crit": "bad", "warn": "warn", "info": "accent"}


def sev_color(ev):
    return col("accent2") if ev.kind == "action" else col(SEV_KEY.get(ev.severity, "accent"))


def short_time(ts):
    if time.strftime("%Y%m%d", time.localtime(ts)) == time.strftime("%Y%m%d"):
        return time.strftime("%H:%M:%S", time.localtime(ts))
    return fmt_dt(ts)


class EventDelegate(QStyledItemDelegate):
    def sizeHint(self, option, index):
        return QSize(0, 66)

    def paint(self, p, option, index):
        ev = index.data(Qt.UserRole)
        p.save()
        p.setRenderHint(QPainter.Antialiasing)
        r = QRectF(option.rect).adjusted(2, 2, -2, -2)
        if option.state & QStyle.State_Selected:
            p.setBrush(col("accent", .18))
        elif option.state & QStyle.State_MouseOver:
            p.setBrush(col("card2"))
        else:
            p.setBrush(Qt.NoBrush)
        p.setPen(Qt.NoPen)
        p.drawRoundedRect(r, 11, 11)
        p.setBrush(sev_color(ev))
        p.drawRoundedRect(QRectF(r.x() + 7, r.y() + 10, 4, r.height() - 20), 2, 2)
        f = QFont(option.font)
        f.setPixelSize(13)
        f.setBold(True)
        p.setFont(f)
        fm = QFontMetrics(f)
        tm = short_time(ev.ts)
        f2 = QFont(f)
        f2.setBold(False)
        f2.setPixelSize(11)
        tw = QFontMetrics(f2).horizontalAdvance(tm) + 8
        p.setPen(col("text"))
        p.drawText(QRectF(r.x() + 20, r.y() + 8, r.width() - tw - 30, 22), Qt.AlignVCenter | Qt.AlignLeft,
                   fm.elidedText(E.title(ev), Qt.ElideRight, int(r.width() - tw - 34)))
        p.setFont(f2)
        p.setPen(col("muted"))
        p.drawText(QRectF(r.right() - tw - 6, r.y() + 8, tw, 22), Qt.AlignVCenter | Qt.AlignRight, tm)
        fm2 = QFontMetrics(f2)
        p.drawText(QRectF(r.x() + 20, r.y() + 32, r.width() - 30, 22), Qt.AlignVCenter | Qt.AlignLeft,
                   fm2.elidedText(E.summary(ev), Qt.ElideRight, int(r.width() - 34)))
        p.restore()


class WriterRow(QFrame):
    def __init__(self, w):
        super().__init__()
        self.setObjectName("row")
        self.w = w
        v = QVBoxLayout(self)
        v.setContentsMargins(14, 12, 12, 12)
        v.setSpacing(6)
        top = QHBoxLayout()
        av = QLabel((w.name[:1] or "?").upper())
        av.setFixedSize(36, 36)
        av.setAlignment(Qt.AlignCenter)
        c = AVATAR[sum(map(ord, w.name)) % len(AVATAR)]
        av.setStyleSheet(f"background:{c.name()}; color:white; border-radius:18px; font-weight:700; font-size:15px;")
        top.addWidget(av)
        t = QVBoxLayout()
        t.setSpacing(0)
        t.addWidget(label(f"{w.name}  <span style='color:{T['muted']}'>PID {w.pid}</span>", "h3"))
        t.addWidget(label(tr("wrote {size} during the check · about {rate}/min", size=human(w.written),
                             rate=human(w.rate * 60)), "small", True))
        top.addLayout(t, 1)
        v.addLayout(top)
        btns = QHBoxLayout()
        btns.addStretch()
        self.b_pause = QPushButton("  " + tr("Pause"))
        self.b_pause.setIcon(icon("pause", T["text"], 16))
        self.b_pause.clicked.connect(self.pause)
        self.b_kill = QPushButton("  " + tr("Terminate"))
        self.b_kill.setObjectName("danger")
        self.b_kill.setIcon(icon("x", T["bad"], 16))
        self.b_kill.clicked.connect(self.kill)
        btns.addWidget(self.b_pause)
        btns.addWidget(self.b_kill)
        v.addLayout(btns)
        if w.cmdline:
            v.addWidget(ElideLabel(w.cmdline, "small"))
        for path, size in w.files:
            r = QHBoxLayout()
            b = QPushButton()
            b.setObjectName("ghost")
            b.setIcon(icon("folder", T["accent"], 16))
            b.setToolTip(tr("Show in file manager"))
            b.clicked.connect(functools.partial(open_dir, path))
            r.addWidget(b)
            r.addWidget(ElideLabel(path, "small"), 1)
            r.addWidget(label(human(size), "h3"))
            v.addLayout(r)

    def _log(self, action):
        store.add(Event(ts=time.time(), kind="action", action=action, name=self.w.name, pid=self.w.pid))

    def pause(self):
        try:
            p = psutil.Process(self.w.pid)
            if p.status() == psutil.STATUS_STOPPED:
                p.resume()
                self.b_pause.setText("  " + tr("Pause"))
                self.b_pause.setIcon(icon("pause", T["text"], 16))
                self._log("resume")
            else:
                p.suspend()
                self.b_pause.setText("  " + tr("Resume"))
                self.b_pause.setIcon(icon("play", T["text"], 16))
                self._log("pause")
        except psutil.Error as e:
            QMessageBox.warning(self, "DiskWatch", tr("Failed: {error}", error=str(e)))

    def kill(self):
        if QMessageBox.question(self, "DiskWatch",
                                tr("Terminate {name} (PID {pid})?\nUnsaved data in it will be lost.",
                                   name=self.w.name, pid=self.w.pid),
                                QMessageBox.Yes | QMessageBox.No, QMessageBox.No) == QMessageBox.Yes:
            try:
                psutil.Process(self.w.pid).terminate()
                self.b_kill.setEnabled(False)
                self.b_kill.setText("  " + tr("Terminated"))
                self._log("terminate")
            except psutil.Error as e:
                QMessageBox.warning(self, "DiskWatch", tr("Failed: {error}", error=str(e)))


def tile(title, value, sub=""):
    f = QFrame()
    f.setObjectName("row")
    v = QVBoxLayout(f)
    v.setContentsMargins(14, 10, 14, 10)
    v.setSpacing(0)
    v.addWidget(label(title, "small", True))
    v.addWidget(label(value, "big2", True))
    v.addWidget(label(sub, "small", True))
    return f


class EventsPage(QWidget):
    analyze = Signal(str)

    def __init__(self):
        super().__init__()
        self.filter, self.rows = "all", []
        outer = QVBoxLayout(self)
        outer.setContentsMargins(32, 28, 32, 24)
        outer.setSpacing(12)
        head = QHBoxLayout()
        col_ = QVBoxLayout()
        col_.setSpacing(2)
        col_.addWidget(label(tr("Events"), "h1"))
        col_.addWidget(label(tr("Alerts about fast disk growth or low space, and what you did about them"), "muted"))
        head.addLayout(col_, 1)
        self.clear_btn = QPushButton(tr("Clear history"))
        self.clear_btn.clicked.connect(store.clear)
        head.addWidget(self.clear_btn, 0, Qt.AlignTop)
        outer.addLayout(head)
        seg = QHBoxLayout()
        seg.setSpacing(8)
        self.grp = QButtonGroup(self)
        for i, (key, name) in enumerate((("all", tr("All")), ("alerts", tr("Disk alerts")), ("actions", tr("Your actions")))):
            b = QPushButton(name)
            b.setObjectName("seg")
            b.setCheckable(True)
            b.setChecked(i == 0)
            self.grp.addButton(b, i)
            b.clicked.connect(functools.partial(self.set_filter, key))
            seg.addWidget(b)
        seg.addStretch()
        self.count = label("", "small")
        seg.addWidget(self.count)
        outer.addLayout(seg)

        body = QHBoxLayout()
        body.setSpacing(14)
        lc = QFrame()
        lc.setObjectName("card")
        lc.setFixedWidth(350)
        lv = QVBoxLayout(lc)
        lv.setContentsMargins(8, 8, 8, 8)
        self.lst = QListWidget()
        self.lst.setMouseTracking(True)
        self.lst.setItemDelegate(EventDelegate(self.lst))
        self.lst.setVerticalScrollMode(QListWidget.ScrollPerPixel)
        self.lst.currentRowChanged.connect(self.show_row)
        lv.addWidget(self.lst)
        self.empty = label(tr("All quiet. No suspicious disk growth so far."), "muted", True)
        self.empty.setAlignment(Qt.AlignCenter)
        lv.addWidget(self.empty)
        body.addWidget(lc)
        rc = QFrame()
        rc.setObjectName("card")
        rv = QVBoxLayout(rc)
        rv.setContentsMargins(0, 0, 0, 0)
        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setFrameShape(QFrame.NoFrame)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        rv.addWidget(self.scroll)
        body.addWidget(rc, 1)
        outer.addLayout(body, 1)
        store.added.connect(self.on_added)
        store.cleared.connect(self.fill)
        self.fill()


    def set_filter(self, key):
        self.filter = key
        self.fill()

    def visible(self, ev):
        return self.filter == "all" or (self.filter == "alerts") == (ev.kind != "action")

    def fill(self):
        self.lst.blockSignals(True)
        self.lst.clear()
        self.rows = [e for e in reversed(store.events) if self.visible(e)]
        for e in self.rows:
            it = QListWidgetItem()
            it.setData(Qt.UserRole, e)
            self.lst.addItem(it)
        self.lst.blockSignals(False)
        self.empty.setVisible(not self.rows)
        self.lst.setVisible(bool(self.rows))
        self.count.setText(nt("events", len(self.rows)))
        if self.rows:
            self.lst.setCurrentRow(0)
            self.show_row(0)
        else:
            self.show_row(-1)

    def on_added(self, ev):
        self.fill()


    def show_row(self, i):
        w = QWidget()
        w.setObjectName("page")
        v = QVBoxLayout(w)
        v.setContentsMargins(26, 22, 26, 22)
        v.setSpacing(12)
        if i < 0 or i >= len(self.rows):
            v.addWidget(label(tr("Select an event on the left to see what happened."), "muted", True))
            v.addStretch()
            self.scroll.setWidget(w)
            return
        ev = self.rows[i]
        top = QHBoxLayout()
        ic = QLabel()
        ic.setPixmap(pix("alert" if ev.kind != "action" else "activity", sev_color(ev).name(), 26))
        top.addWidget(ic)
        t = QVBoxLayout()
        t.setSpacing(0)
        t.addWidget(label(E.title(ev), "h2" if False else "big2", True))
        sub = fmt_dt(ev.ts) + ("  ·  " + E.severity_name(ev.severity) if ev.kind != "action" else "")
        t.addWidget(label(sub, "muted"))
        top.addLayout(t, 1)
        v.addLayout(top)
        if ev.kind == "action":
            v.addWidget(label(E.action_detail(ev), "", True))
            v.addStretch()
            self.scroll.setWidget(w)
            return
        tiles = QGridLayout()
        tiles.setSpacing(10)
        items = []
        if ev.kind == "growth":
            items += [tile(tr("Written"), human(ev.delta), tr("in {time}", time=dur(ev.window))),
                      tile(tr("Speed"), tr("{v}/min", v=human(ev.rate * 60))),
                      tile(tr("Full in"), dur(ev.eta) if 0 < ev.eta < 7 * 86400 else "—", tr("at this speed"))]
        items.append(tile(tr("Free now"), human(ev.free), tr("of {total}", total=human(ev.total))))
        for i, t_ in enumerate(items):
            tiles.addWidget(t_, i // 2, i % 2)
        tiles.setColumnStretch(0, 1)
        tiles.setColumnStretch(1, 1)
        v.addLayout(tiles)
        bar = QProgressBar()
        bar.setRange(0, 100)
        bar.setValue(int(ev.percent))
        bar.setTextVisible(False)
        bar.setStyleSheet(f"QProgressBar::chunk{{background:{T[SEV_KEY.get(ev.severity, 'accent')]};}}")
        v.addWidget(bar)
        v.addWidget(label(tr("{pct}% of “{mount}” is used", pct=fmt_num(ev.percent, 0), mount=ev.mount), "small"))

        self._section(v, tr("What happened"))
        for para in E.what_happened(ev):
            v.addWidget(label(para, "", True))
        self._section(v, tr("Why you got this alert"))
        v.addWidget(label(E.why(ev), "", True))
        self._section(v, tr("Who is writing to the disk"))
        if ev.writers:
            for wr in ev.writers:
                v.addWidget(WriterRow(wr))
        else:
            hint = (tr("DiskWatch could not see other users' processes. Run it as administrator/root to see them.")
                    if ev.restricted else
                    tr("No single program was found writing heavily during the check. The growth may come from the "
                       "system itself (snapshots, journal, swap) or it may have stopped already. Open Analyze to see "
                       "which folders are the largest."))
            v.addWidget(label(hint, "muted", True))
        self._section(v, tr("What you can do"))
        for tip in E.tips(ev):
            v.addWidget(label("•  " + tip, "", True))
        b = QPushButton("  " + tr("Analyze this disk"))
        b.setObjectName("primary")
        b.setIcon(icon("map", "#ffffff", 16))
        b.clicked.connect(lambda: self.analyze.emit(ev.mount))
        row = QHBoxLayout()
        row.addWidget(b)
        row.addStretch()
        v.addLayout(row)
        v.addStretch()
        self.scroll.setWidget(w)

    @staticmethod
    def _section(v, text):
        v.addSpacing(6)
        v.addWidget(label(text, "h3"))
