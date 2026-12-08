
import collections

from PySide6.QtCore import QTimer, Qt, Signal
from PySide6.QtGui import QGuiApplication
from PySide6.QtWidgets import QFrame, QGridLayout, QHBoxLayout, QPushButton, QVBoxLayout, QWidget, QLabel

from .cleanup import CleanupScanner
from .common import label, page_scroll, state_key
from .i18n import dur, nt, tr
from .theme import T, bus, human, icon, pix
from .widgets import DonutGauge, Sparkline

MB = 1024 * 1024


class StatCard(QFrame):
    def __init__(self, icon_name, title, color="accent", spark=False):
        super().__init__()
        self.setObjectName("card")
        self.icon_name, self.color = icon_name, color
        v = QVBoxLayout(self)
        v.setContentsMargins(18, 16, 18, 14)
        v.setSpacing(3)
        head = QHBoxLayout()
        self.ic = QLabel()
        head.addWidget(self.ic)
        head.addWidget(label(title, "muted"))
        head.addStretch()
        v.addLayout(head)
        self.value = label("—", "big")
        self.sub = label("", "small", True)
        v.addWidget(self.value)
        v.addWidget(self.sub)
        self.spark = None
        if spark:
            self.spark = Sparkline(color)
            self.spark.setFixedHeight(42)
            v.addWidget(self.spark)
        else:
            v.addStretch()
        bus.theme_changed.connect(self.retheme)
        self.retheme()

    def retheme(self):
        self.ic.setPixmap(pix(self.icon_name, T[self.color], 18))


class DiskCard(QFrame):
    analyze = Signal(str)

    def __init__(self, m):
        super().__init__()
        self.setObjectName("card")
        self.path = m.path
        self.hist = collections.deque(maxlen=90)
        h = QHBoxLayout(self)
        h.setContentsMargins(20, 18, 20, 18)
        h.setSpacing(20)
        self.gauge = DonutGauge()
        self.gauge.setFixedSize(108, 108)
        h.addWidget(self.gauge)
        c = QVBoxLayout()
        c.setSpacing(2)
        self.name, self.meta = label("", "h3"), label("", "small")
        self.free, self.used = label("", "big2"), label("", "small")
        self.trend = label("", "small")
        self.spark = Sparkline("accent", autoscale=True)
        self.spark.setFixedHeight(28)
        btn = QPushButton(tr("Analyze"))
        btn.setObjectName("primary")
        btn.setCursor(Qt.PointingHandCursor)
        btn.clicked.connect(lambda: self.analyze.emit(self.path))
        for w in (self.name, self.meta):
            c.addWidget(w)
        c.addSpacing(4)
        for w in (self.free, self.used, self.trend, self.spark):
            c.addWidget(w)
        row = QHBoxLayout()
        row.addStretch()
        row.addWidget(btn)
        c.addLayout(row)
        h.addLayout(c, 1)

    def update_mount(self, m, ts):
        self.name.setText(m.path)
        self.meta.setText(f"{m.device} · {m.fstype}")
        self.free.setText(tr("{size} free", size=human(m.free)))
        self.used.setText(tr("{used} of {total}", used=human(m.used), total=human(m.total)))
        self.hist.append((ts, m.used))
        self.spark.set_data([u for _, u in self.hist])
        self.gauge.set_value(m.percent, state_key(m.percent))
        pts = [p for p in self.hist if ts - p[0] <= 120]
        txt, key = tr("Stable"), "muted"
        if len(pts) >= 4 and pts[-1][0] > pts[0][0]:
            slope = (pts[-1][1] - pts[0][1]) / (pts[-1][0] - pts[0][0])      # байт/с
            if slope * 60 > 5 * MB:
                txt = tr("Growing {rate}/min", rate=human(slope * 60))
                if m.free / slope < 7 * 86400:
                    txt += " · " + tr("full in {eta}", eta=dur(m.free / slope))
                key = "warn"
            elif slope * 60 < -5 * MB:
                txt, key = tr("Shrinking {rate}/min", rate=human(-slope * 60)), "ok"
        self.trend.setText(txt)
        self.trend.setStyleSheet(f"color:{T[key]};")


class CleanupRow(QFrame):
    def __init__(self, spot, analyze):
        super().__init__()
        self.setObjectName("row")
        h = QHBoxLayout(self)
        h.setContentsMargins(14, 10, 10, 10)
        v = QVBoxLayout()
        v.setSpacing(0)
        v.addWidget(label(spot.title, "h3"))
        p = label(spot.path, "small")
        p.setTextInteractionFlags(Qt.TextSelectableByMouse)
        v.addWidget(p)
        h.addLayout(v, 1)
        h.addWidget(label(human(spot.size), "h3"))
        b = QPushButton(tr("Analyze"))
        b.clicked.connect(lambda: analyze.emit(spot.path))
        h.addWidget(b)
        if spot.cmd:
            c = QPushButton(tr("Copy command"))
            c.setToolTip(spot.cmd)
            c.clicked.connect(lambda: QGuiApplication.clipboard().setText(spot.cmd))
            h.addWidget(c)


class Dashboard(QWidget):
    analyze = Signal(str)

    def __init__(self, cfg):
        super().__init__()
        self.cfg, self.cards, self.sig, self._spots = cfg, {}, None, []
        self.w_hist = collections.deque([0] * 60, maxlen=60)
        self.r_hist = collections.deque([0] * 60, maxlen=60)
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        sc, v = page_scroll()
        outer.addWidget(sc)
        v.addWidget(label(tr("Overview"), "h1"))
        v.addWidget(label(tr("State of your disks in real time"), "muted"))
        row = QGridLayout()
        row.setSpacing(14)
        self.s_w = StatCard("upload", tr("Disk write"), "accent2", True)
        self.s_r = StatCard("download", tr("Disk read"), "accent", True)
        self.s_f = StatCard("drive", tr("Total free space"))
        self.s_m = StatCard("shield", tr("Monitoring"), "ok")
        for i, w in enumerate((self.s_w, self.s_r, self.s_f, self.s_m)):
            row.addWidget(w, 0, i)
            row.setColumnStretch(i, 1)
        v.addLayout(row)
        v.addSpacing(6)
        v.addWidget(label(tr("Disks"), "h3"))
        self.grid = QGridLayout()
        self.grid.setSpacing(14)
        v.addLayout(self.grid)
        v.addSpacing(6)
        head = QHBoxLayout()
        head.addWidget(label(tr("Free up space"), "h3"))
        head.addStretch()
        self.rescan = QPushButton("  " + tr("Refresh"))
        self.rescan.clicked.connect(self.scan_cleanup)
        head.addWidget(self.rescan)
        v.addLayout(head)
        self.cl_note = label(tr("Looking for large caches…"), "muted", True)
        v.addWidget(self.cl_note)
        self.cl_box = QVBoxLayout()
        self.cl_box.setSpacing(8)
        v.addLayout(self.cl_box)
        v.addStretch()
        self.cleaner = None
        bus.theme_changed.connect(self.retheme)
        self.retheme()
        self.set_monitor_state(not cfg_paused(cfg))
        QTimer.singleShot(1500, self.scan_cleanup)

    def retheme(self):
        self.rescan.setIcon(icon("refresh", T["muted"], 16))

    def set_monitor_state(self, active):
        self.s_m.value.setText(tr("Active") if active else tr("Paused"))
        self.s_m.color = "ok" if active else "warn"
        self.s_m.retheme()
        self.s_m.sub.setText(tr("Alerts: more than {rate}/min or {pct}% full",
                                rate=human(self.cfg.growth_mb_min * MB), pct=self.cfg.used_percent))

    def scan_cleanup(self):
        if self.cleaner and self.cleaner.isRunning():
            return
        self._spots = []
        self._render_spots()
        self.cl_note.setText(tr("Looking for large caches…"))
        self.cleaner = CleanupScanner()
        self.cleaner.found.connect(self._spot)
        self.cleaner.finished_all.connect(self._spots_done)
        self.cleaner.start()

    def _render_spots(self):
        while self.cl_box.count():
            w = self.cl_box.takeAt(0).widget()
            if w:
                w.deleteLater()
        for sp in self._spots:
            self.cl_box.addWidget(CleanupRow(sp, self.analyze))

    def _spot(self, s):
        self._spots.append(s)
        self._spots.sort(key=lambda x: -x.size)
        self._render_spots()

    def _spots_done(self):
        self.cl_note.setText(tr("Nothing is deleted automatically. Use Analyze to review a folder and remove what you do not need.")
                             if self._spots else tr("No large caches found. Everything is clean."))

    def stop(self):
        if self.cleaner:
            self.cleaner.cancel()
            self.cleaner.wait(2000)

    def on_sample(self, s):
        self.w_hist.append(s.w_bps)
        self.r_hist.append(s.r_bps)
        self.s_w.value.setText(tr("{v}/s", v=human(s.w_bps)))
        self.s_w.sub.setText(tr("peak in the last minute: {v}/s", v=human(max(self.w_hist))))
        self.s_w.spark.set_data(self.w_hist)
        self.s_r.value.setText(tr("{v}/s", v=human(s.r_bps)))
        self.s_r.sub.setText(tr("peak in the last minute: {v}/s", v=human(max(self.r_hist))))
        self.s_r.spark.set_data(self.r_hist)
        self.s_f.value.setText(human(sum(m.free for m in s.mounts)))
        self.s_f.sub.setText(tr("of {total} on {disks}", total=human(sum(m.total for m in s.mounts)),
                                disks=nt("disks", len(s.mounts))))
        sig = tuple(m.path for m in s.mounts)
        if sig != self.sig:
            self.sig = sig
            for c in self.cards.values():
                c.deleteLater()
            self.cards = {}
            for m in s.mounts:
                c = DiskCard(m)
                c.analyze.connect(self.analyze)
                self.cards[m.path] = c
            self.reflow()
        for m in s.mounts:
            self.cards[m.path].update_mount(m, s.ts)

    def reflow(self):
        cols = max(1, (self.width() - 64) // 470)
        while self.grid.count():
            self.grid.takeAt(0)
        for i, c in enumerate(self.cards.values()):
            self.grid.addWidget(c, i // cols, i % cols)
        for i in range(cols):
            self.grid.setColumnStretch(i, 1)

    def resizeEvent(self, e):
        super().resizeEvent(e)
        self.reflow()


def cfg_paused(cfg):
    return False
