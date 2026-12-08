
from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import QApplication, QHBoxLayout, QMenu, QPushButton, QSlider, QVBoxLayout, QWidget

from .common import hline, label, page_scroll
from .config import set_autostart
from .i18n import LANGS, current, tr
from .theme import T, icon, qss, set_theme
from .widgets import Switch, card

MB = 1024 * 1024


class SettingsPage(QWidget):
    test_alert = Signal()
    language_changed = Signal(str)

    def __init__(self, cfg):
        super().__init__()
        self.cfg, self.mounts = cfg, []
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        sc, v = page_scroll()
        outer.addWidget(sc)
        v.addWidget(label(tr("Settings"), "h1"))
        v.addWidget(label(tr("Changes apply instantly"), "muted"))

        box = self.section(v, tr("Language"))
        r = QHBoxLayout()
        r.addWidget(self._texts(tr("Interface language"), tr("Applies immediately, no restart needed")), 1)
        self.lang_btn = QPushButton("  " + dict(LANGS)[current()])
        self.lang_btn.setIcon(icon("globe", T["text"], 16))
        m = QMenu(self)
        for code, name in LANGS:
            m.addAction(("✓  " if code == current() else "      ") + name, lambda c=code: self.language_changed.emit(c))
        self.lang_btn.setMenu(m)
        r.addWidget(self.lang_btn)
        box.addLayout(r)

        box = self.section(v, tr("Monitoring"))
        self.slider(box, tr("Polling period"), tr("How often to check free space"), "interval", 1, 30, lambda x: tr("{n} s", n=x))
        self.slider(box, tr("Measuring window"), tr("Over what time to measure growth speed"), "window", 10, 120, lambda x: tr("{n} s", n=x))
        self.slider(box, tr("Growth speed limit"), tr("Alert if a disk fills faster than this"), "growth_mb_min", 50, 5000,
                    lambda x: tr("{n} MB/min", n=x), 50)
        self.slider(box, tr("Fullness limit"), tr("Alert if a disk is fuller than this"), "used_percent", 70, 99, lambda x: f"{x} %")
        self.slider(box, tr("Pause between alerts"), tr("Do not repeat for the same disk"), "cooldown_min", 1, 60,
                    lambda x: tr("{n} min", n=x), last=True)

        self.disks_box = self.section(v, tr("Monitored disks"))
        self.disks_box.addWidget(label(tr("Waiting for the first measurement…"), "muted"))

        box = self.section(v, tr("Behavior"))
        self.toggle(box, tr("Dark theme"), tr("Switch between dark and light appearance"), "dark", self._theme)
        self.toggle(box, tr("System notifications"), tr("Show pop-up messages about alerts"), "native_notify")
        self.toggle(box, tr("Minimize to tray on close"), tr("Monitoring keeps running in the background"), "close_to_tray")
        self.toggle(box, tr("Start with the system"), tr("Launch in the tray at login"), "autostart", set_autostart, last=True)

        box = self.section(v, tr("Test"))
        r = QHBoxLayout()
        r.addWidget(self._texts(tr("Test alert"), tr("See how an alert looks")), 1)
        b = QPushButton(tr("Show"))
        b.setObjectName("primary")
        b.clicked.connect(self.test_alert)
        r.addWidget(b)
        box.addLayout(r)
        v.addStretch()

    def section(self, v, title):
        v.addWidget(label(title, "h3"))
        c = card()
        lay = QVBoxLayout(c)
        lay.setContentsMargins(20, 14, 20, 14)
        lay.setSpacing(12)
        v.addWidget(c)
        return lay

    def _texts(self, title, desc):
        w = QWidget()
        l = QVBoxLayout(w)
        l.setContentsMargins(0, 0, 0, 0)
        l.setSpacing(0)
        l.addWidget(label(title))
        l.addWidget(label(desc, "small", True))
        return w

    def slider(self, box, title, desc, key, lo, hi, fmt, step=1, last=False):
        r = QHBoxLayout()
        r.addWidget(self._texts(title, desc), 1)
        s = QSlider(Qt.Horizontal)
        s.setRange(lo // step, hi // step)
        s.setValue(int(getattr(self.cfg, key)) // step)
        s.setFixedWidth(220)
        val = label(fmt(s.value() * step))
        val.setMinimumWidth(110)
        val.setAlignment(Qt.AlignRight | Qt.AlignVCenter)

        def ch(x):
            val.setText(fmt(x * step))
            self.cfg.set(key, x * step)
        s.valueChanged.connect(ch)
        r.addWidget(s)
        r.addWidget(val)
        box.addLayout(r)
        if not last:
            box.addWidget(hline())

    def toggle(self, box, title, desc, key, extra=None, last=False):
        r = QHBoxLayout()
        r.addWidget(self._texts(title, desc), 1)
        sw = Switch(bool(getattr(self.cfg, key)))

        def ch(on):
            self.cfg.set(key, on)
            if extra:
                extra(on)
        sw.toggled.connect(ch)
        r.addWidget(sw)
        box.addLayout(r)
        if not last:
            box.addWidget(hline())

    def set_mounts(self, mounts):
        sig = [m.path for m in mounts]
        if sig == [m.path for m in self.mounts]:
            return
        self.mounts = mounts
        while self.disks_box.count():
            it = self.disks_box.takeAt(0)
            if it.widget():
                it.widget().deleteLater()
            elif it.layout():
                while it.layout().count():
                    w = it.layout().takeAt(0).widget()
                    if w:
                        w.deleteLater()
        ignored = set(filter(None, str(self.cfg.ignored).split("|")))
        for i, m in enumerate(mounts):
            from .i18n import human
            r = QHBoxLayout()
            r.addWidget(self._texts(m.path, f"{m.device} · {human(m.total)}"), 1)
            sw = Switch(m.path not in ignored)
            sw.toggled.connect(lambda on, p=m.path: self._set_ignored(p, on))
            r.addWidget(sw)
            self.disks_box.addLayout(r)
            if i < len(mounts) - 1:
                self.disks_box.addWidget(hline())

    def _set_ignored(self, path, monitored):
        s = set(filter(None, str(self.cfg.ignored).split("|")))
        (s.discard if monitored else s.add)(path)
        self.cfg.set("ignored", "|".join(sorted(s)))

    def _theme(self, dark):
        set_theme(dark)
        QApplication.instance().setStyleSheet(qss())
