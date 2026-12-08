
import sys
import time

from PySide6.QtCore import QDir, QLockFile, Qt, QTimer
from PySide6.QtGui import QAction
from PySide6.QtWidgets import (QApplication, QFrame, QHBoxLayout, QLabel, QMainWindow, QMenu, QPushButton,
                               QStackedWidget, QSystemTrayIcon, QVBoxLayout, QWidget)

from . import __version__, i18n
from .analyzer import Analyzer
from .common import label
from .config import APP, Config
from .dashboard import Dashboard
from .events import Event, Writer, store, summary, title
from .events_page import EventsPage
from .i18n import tr
from .monitor import Monitor
from .settings_page import SettingsPage
from .theme import T, app_icon, bus, human, icon, qss, set_theme
from .widgets import Dot, NavButton

MB = 1024 * 1024


class Banner(QFrame):
    def __init__(self):
        super().__init__()
        self.setObjectName("banner")
        h = QHBoxLayout(self)
        h.setContentsMargins(16, 10, 10, 10)
        self.text = QLabel()
        self.text.setWordWrap(True)
        self.text.setTextFormat(Qt.RichText)
        h.addWidget(self.text, 1)
        self.more = QPushButton(tr("Details"))
        self.more.setObjectName("primary")
        self.close_btn = QPushButton()
        self.close_btn.setObjectName("ghost")
        self.close_btn.clicked.connect(self.hide)
        h.addWidget(self.more)
        h.addWidget(self.close_btn)
        self.hide()
        bus.theme_changed.connect(self.retheme)
        self.retheme()

    def retheme(self):
        self.close_btn.setIcon(icon("x", T["muted"], 16))


class MainWindow(QMainWindow):
    def __init__(self, cfg):
        super().__init__()
        self.cfg, self.unseen, self.last_sample = cfg, 0, None
        self.setWindowTitle(APP)
        self.setWindowIcon(app_icon())
        self.resize(1280, 800)
        self.setMinimumSize(1000, 660)
        self.tray = None
        self.build_ui()
        self.build_tray()
        self.monitor = Monitor(cfg)
        self.monitor.sample.connect(self.on_sample)
        self.monitor.alert.connect(store.add)
        store.added.connect(self.on_event)
        self.monitor.start()


    def build_ui(self, prev=None):
        root = QWidget()
        root.setObjectName("root")
        h = QHBoxLayout(root)
        h.setContentsMargins(0, 0, 0, 0)
        h.setSpacing(0)
        side = QFrame()
        side.setObjectName("sidebar")
        side.setFixedWidth(232)
        sv = QVBoxLayout(side)
        sv.setContentsMargins(14, 20, 14, 16)
        sv.setSpacing(4)
        logo = QHBoxLayout()
        lic = QLabel()
        lic.setPixmap(app_icon().pixmap(34, 34))
        logo.addWidget(lic)
        logo.addWidget(label("DiskWatch", "logo"))
        logo.addStretch()
        sv.addLayout(logo)
        sv.addSpacing(18)
        self.nav = []
        for i, (ic, name) in enumerate((("drive", tr("Overview")), ("map", tr("Analysis")),
                                        ("bell", tr("Events")), ("sliders", tr("Settings")))):
            b = NavButton(ic, name)
            b.clicked.connect(lambda _=False, i=i: self.goto(i))
            sv.addWidget(b)
            self.nav.append(b)
        sv.addStretch()
        st = QHBoxLayout()
        self.dot = Dot("warn" if self.monitor_paused() else "ok")
        st.addWidget(self.dot)
        self.status = label(tr("Monitoring is paused") if self.monitor_paused() else tr("Monitoring is active"), "small")
        st.addWidget(self.status, 1)
        sv.addLayout(st)
        self.theme_btn = QPushButton()
        self.theme_btn.setObjectName("ghost")
        self.theme_btn.setCursor(Qt.PointingHandCursor)
        self.theme_btn.setStyleSheet("text-align:left; padding:8px 10px;")
        self.theme_btn.clicked.connect(self.toggle_theme)
        sv.addWidget(self.theme_btn)
        sv.addWidget(label(f"v{__version__} · MIT", "small"))
        h.addWidget(side)

        right = QVBoxLayout()
        right.setContentsMargins(24, 16, 24, 0)
        self.banner = Banner()
        self.banner.more.clicked.connect(lambda: (self.goto(2), self.banner.hide()))
        right.addWidget(self.banner)
        self.stack = QStackedWidget()
        right.addWidget(self.stack, 1)
        h.addLayout(right, 1)

        self.dash = Dashboard(self.cfg)
        self.analyzer = Analyzer(self.cfg)
        self.events = EventsPage()
        self.settings = SettingsPage(self.cfg)
        for p in (self.dash, self.analyzer, self.events, self.settings):
            self.stack.addWidget(p)
        self.dash.analyze.connect(self.analyze_path)
        self.events.analyze.connect(self.analyze_path)
        self.settings.test_alert.connect(self.fake_alert)
        self.settings.language_changed.connect(lambda c: QTimer.singleShot(0, lambda: self.apply_language(c)))
        self.nav[0].setChecked(True)
        self.nav[2].badge = self.unseen
        bus.theme_changed.connect(self.retheme)
        self.retheme()
        if prev:
            self.analyzer.adopt(prev)
        if self.last_sample:
            self.on_sample(self.last_sample)
        self.setCentralWidget(root)

    def apply_language(self, code):
        self.cfg.set("lang", code)
        i18n.set_language(code)
        self.dash.stop()
        self.analyzer.stop()
        old, idx = self.analyzer, self.stack.currentIndex() if hasattr(self, "stack") else 3
        self.build_ui(prev=old)
        self.goto(3)
        self.build_tray_menu()

    def monitor_paused(self):
        return bool(getattr(getattr(self, "monitor", None), "paused", False))

    def retheme(self):
        self.theme_btn.setIcon(icon("sun" if T["dark"] else "moon", T["muted"], 18))
        self.theme_btn.setText("  " + (tr("Light theme") if T["dark"] else tr("Dark theme")))

    def toggle_theme(self):
        dark = not T["dark"]
        self.cfg.set("dark", dark)
        set_theme(dark)
        QApplication.instance().setStyleSheet(qss())

    def goto(self, i):
        self.stack.setCurrentIndex(i)
        for j, b in enumerate(self.nav):
            b.setChecked(j == i)
        if i == 2:
            self.unseen = 0
            self.nav[2].badge = 0
            self.nav[2].update()

    def analyze_path(self, path):
        self.goto(1)
        self.analyzer.scan(path)


    def build_tray(self):
        if not QSystemTrayIcon.isSystemTrayAvailable():
            return
        self.tray = QSystemTrayIcon(app_icon(), self)
        self.tray.activated.connect(lambda r: self.show_normal() if r == QSystemTrayIcon.Trigger else None)
        self.tray.messageClicked.connect(lambda: (self.show_normal(), self.goto(2)))
        self.menu = QMenu()
        self.tray.setContextMenu(self.menu)
        self.build_tray_menu()
        self.tray.show()

    def build_tray_menu(self):
        if not self.tray:
            return
        self.menu.clear()
        self.menu.addAction(tr("Open DiskWatch"), self.show_normal)
        self.pause_act = QAction(tr("Pause monitoring"), self.menu, checkable=True)
        self.pause_act.setChecked(self.monitor_paused())
        self.pause_act.toggled.connect(self.set_paused)
        self.menu.addAction(self.pause_act)
        self.menu.addSeparator()
        self.menu.addAction(tr("Quit"), QApplication.quit)

    def set_paused(self, paused):
        self.monitor.paused = paused
        self.dot.set_key("warn" if paused else "ok")
        self.status.setText(tr("Monitoring is paused") if paused else tr("Monitoring is active"))
        self.dash.set_monitor_state(not paused)


    def on_sample(self, s):
        self.last_sample = s
        self.dash.on_sample(s)
        self.analyzer.set_mounts(s.mounts)
        self.settings.set_mounts(s.mounts)
        if self.tray:
            self.tray.setToolTip(tr("DiskWatch\nWrite: {v}/s", v=human(s.w_bps)))

    def on_event(self, ev):
        if ev.kind == "action":
            return
        if not (self.stack.currentIndex() == 2 and self.isActiveWindow()):
            self.unseen += 1
            self.nav[2].badge = self.unseen
            self.nav[2].update()
            self.banner.text.setText(f"<b>{title(ev)}</b><br>{summary(ev)}")
            self.banner.show()
        top = ev.writers[0] if ev.writers else None
        msg = summary(ev)
        if top:
            msg += "\n" + tr("Process {name} (PID {pid})", name=top.name, pid=top.pid)
            if top.files:
                msg += " → " + top.files[0][0]
        if self.cfg.native_notify and self.tray:
            self.tray.showMessage(title(ev), msg, QSystemTrayIcon.Warning, 20000)

    def fake_alert(self):
        store.add(Event(
            ts=time.time(), kind="growth", severity="crit", mount="/", free=48 * 1024 * MB, total=500 * 1024 * MB,
            percent=90.4, delta=1400 * MB, rate=70 * MB, window=20, eta=48 * 1024 / 70, limit=self.cfg.growth_mb_min,
            writers=[Writer(4242, "example-app", "example-app --download --output /home/user/big.iso",
                            180 * MB, 72 * MB, [["/home/user/Downloads/big.iso.part", 1400 * MB]], True)]))

    def show_normal(self):
        self.showNormal()
        self.raise_()
        self.activateWindow()

    def closeEvent(self, e):
        if self.tray and self.tray.isVisible() and self.cfg.close_to_tray:
            e.ignore()
            self.hide()
        else:
            e.accept()
            QApplication.quit()

    def shutdown(self):
        self.monitor.stop()
        self.monitor.wait(4000)
        self.dash.stop()
        self.analyzer.stop()


def main():
    app = QApplication(sys.argv)
    app.setWindowIcon(app_icon())
    app.setApplicationName(APP)
    app.setDesktopFileName("diskwatch")
    app.setQuitOnLastWindowClosed(False)
    lock = QLockFile(QDir.temp().filePath("diskwatch.lock"))
    lock.setStaleLockTime(0)
    if not lock.tryLock(100):
        print("DiskWatch is already running")
        return 0
    cfg = Config()
    i18n.set_language(cfg.lang or i18n.detect())
    set_theme(bool(cfg.dark))
    app.setStyleSheet(qss())
    store.load()
    win = MainWindow(cfg)
    app.aboutToQuit.connect(win.shutdown)
    if "--tray" not in sys.argv or not win.tray:
        win.show()
    if "--test-alert" in sys.argv:
        win.fake_alert()
    if "--selftest" in sys.argv:      # проверка сборки: снимок окна и выход
        out = sys.argv[sys.argv.index("--selftest") + 1]

        def finish():
            win.grab().save(out)
            print("SELFTEST OK", win.dash.sig, i18n.current())
            app.quit()
        QTimer.singleShot(3500, finish)
    code = app.exec()
    lock.unlock()
    return code


if __name__ == "__main__":
    sys.exit(main())
