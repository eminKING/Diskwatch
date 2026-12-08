
from functools import lru_cache

from PySide6.QtCore import QObject, Qt, Signal
from PySide6.QtGui import QColor, QIcon, QPainter, QPixmap
from PySide6.QtSvg import QSvgRenderer

from .i18n import human  # noqa: F401  (реэкспорт)

DARK = dict(bg="#0d1017", surface="#11151e", card="#161b26", card2="#1d2331",
            border="#252c3c", track="#232a3a", text="#e9edf6", muted="#8993aa",
            accent="#7b9bff", accent2="#3ee0c0", ok="#4ade80", warn="#fbbf24", bad="#f87171")
LIGHT = dict(bg="#f2f4fa", surface="#ffffff", card="#ffffff", card2="#eef1f8",
             border="#e1e6f0", track="#e6eaf3", text="#171c2b", muted="#667089",
             accent="#4b6bff", accent2="#0fb5a0", ok="#16a34a", warn="#d97706", bad="#dc2626")

T = dict(DARK)
T["dark"] = True


class Bus(QObject):
    theme_changed = Signal()


bus = Bus()


def set_theme(dark: bool):
    T.clear()
    T.update(DARK if dark else LIGHT)
    T["dark"] = dark
    bus.theme_changed.emit()
    icon.cache_clear()
    pix.cache_clear()


def col(key, alpha=None) -> QColor:
    c = QColor(T[key])
    if alpha is not None:
        c.setAlphaF(alpha)
    return c


def rgba(key, a):
    c = QColor(T[key])
    return f"rgba({c.red()},{c.green()},{c.blue()},{a})"


def mix(c1: QColor, c2: QColor, t: float) -> QColor:
    return QColor(int(c1.red() + (c2.red() - c1.red()) * t),
                  int(c1.green() + (c2.green() - c1.green()) * t),
                  int(c1.blue() + (c2.blue() - c1.blue()) * t))




ICONS = {
    "drive": '<path d="M22 12H2"/><path d="M5.45 5.11 2 12v6a2 2 0 0 0 2 2h16a2 2 0 0 0 2-2v-6l-3.45-6.89A2 2 0 0 0 16.76 4H7.24a2 2 0 0 0-1.79 1.11z"/><path d="M6 16h.01"/><path d="M10 16h.01"/>',
    "map": '<rect width="7" height="9" x="3" y="3" rx="1"/><rect width="7" height="5" x="14" y="3" rx="1"/><rect width="7" height="9" x="14" y="12" rx="1"/><rect width="7" height="5" x="3" y="16" rx="1"/>',
    "bell": '<path d="M6 8a6 6 0 0 1 12 0c0 7 3 9 3 9H3s3-2 3-9"/><path d="M10.3 21a1.94 1.94 0 0 0 3.4 0"/>',
    "sliders": '<line x1="21" x2="14" y1="4" y2="4"/><line x1="10" x2="3" y1="4" y2="4"/><line x1="21" x2="12" y1="12" y2="12"/><line x1="8" x2="3" y1="12" y2="12"/><line x1="21" x2="16" y1="20" y2="20"/><line x1="12" x2="3" y1="20" y2="20"/><line x1="14" x2="14" y1="2" y2="6"/><line x1="8" x2="8" y1="10" y2="14"/><line x1="16" x2="16" y1="18" y2="22"/>',
    "folder": '<path d="M20 20a2 2 0 0 0 2-2V8a2 2 0 0 0-2-2h-7.9a2 2 0 0 1-1.69-.9L9.6 3.9A2 2 0 0 0 7.93 3H4a2 2 0 0 0-2 2v13a2 2 0 0 0 2 2Z"/>',
    "up": '<path d="m5 12 7-7 7 7"/><path d="M12 19V5"/>',
    "refresh": '<path d="M3 12a9 9 0 0 1 9-9 9.75 9.75 0 0 1 6.74 2.74L21 8"/><path d="M21 3v5h-5"/><path d="M21 12a9 9 0 0 1-9 9 9.75 9.75 0 0 1-6.74-2.74L3 16"/><path d="M8 16H3v5"/>',
    "moon": '<path d="M12 3a6 6 0 0 0 9 9 9 9 0 1 1-9-9Z"/>',
    "sun": '<circle cx="12" cy="12" r="4"/><path d="M12 2v2"/><path d="M12 20v2"/><path d="m4.93 4.93 1.41 1.41"/><path d="m17.66 17.66 1.41 1.41"/><path d="M2 12h2"/><path d="M20 12h2"/><path d="m6.34 17.66-1.41 1.41"/><path d="m19.07 4.93-1.41 1.41"/>',
    "pause": '<rect x="14" y="4" width="4" height="16" rx="1"/><rect x="6" y="4" width="4" height="16" rx="1"/>',
    "x": '<path d="M18 6 6 18"/><path d="m6 6 12 12"/>',
    "activity": '<path d="M22 12h-2.48a2 2 0 0 0-1.93 1.46l-2.35 8.36a.25.25 0 0 1-.48 0L9.24 2.18a.25.25 0 0 0-.48 0l-2.35 8.36A2 2 0 0 1 4.49 12H2"/>',
    "download": '<path d="M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4"/><path d="m7 10 5 5 5-5"/><path d="M12 15V3"/>',
    "upload": '<path d="M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4"/><path d="m17 8-5-5-5 5"/><path d="M12 3v12"/>',
    "alert": '<path d="m21.73 18-8-14a2 2 0 0 0-3.48 0l-8 14A2 2 0 0 0 4 21h16a2 2 0 0 0 1.73-3"/><path d="M12 9v4"/><path d="M12 17h.01"/>',
    "broom": '<path d="m3 21 9-9"/><path d="M15 3 9 9l6 6 6-6Z"/><path d="m3 21 4-1 2-3"/>',
    "copy": '<rect width="14" height="14" x="8" y="8" rx="2"/><path d="M4 16c-1.1 0-2-.9-2-2V4c0-1.1.9-2 2-2h10c1.1 0 2 .9 2 2"/>',
    "shield": '<path d="M20 13c0 5-3.5 7.5-7.66 8.95a1 1 0 0 1-.67-.01C7.5 20.5 4 18 4 13V6a1 1 0 0 1 1-1c2 0 4.5-1.2 6.24-2.72a1.17 1.17 0 0 1 1.52 0C14.51 3.81 17 5 19 5a1 1 0 0 1 1 1z"/><path d="m9 12 2 2 4-4"/>',
    "play": '<polygon points="6 3 20 12 6 21 6 3"/>',
    "trash": '<path d="M3 6h18"/><path d="M19 6v14c0 1-1 2-2 2H7c-1 0-2-1-2-2V6"/><path d="M8 6V4c0-1 1-2 2-2h4c1 0 2 1 2 2v2"/><path d="M10 11v6"/><path d="M14 11v6"/>',
    "globe": '<circle cx="12" cy="12" r="10"/><path d="M12 2a14.5 14.5 0 0 0 0 20 14.5 14.5 0 0 0 0-20"/><path d="M2 12h20"/>',
    "list": '<path d="M8 6h13"/><path d="M8 12h13"/><path d="M8 18h13"/><path d="M3 6h.01"/><path d="M3 12h.01"/><path d="M3 18h.01"/>',
    "skull": '<circle cx="9" cy="12" r="1"/><circle cx="15" cy="12" r="1"/><path d="M8 20v2h8v-2"/><path d="m12.5 17-.5-1-.5 1h1z"/><path d="M16 20a2 2 0 0 0 1.56-3.25 8 8 0 1 0-11.12 0A2 2 0 0 0 8 20"/>',
}


@lru_cache(maxsize=512)
def pix(name, color, size=20, width=2.0):
    dpr = 2
    svg = (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" '
           f'stroke="{color}" stroke-width="{width}" stroke-linecap="round" '
           f'stroke-linejoin="round">{ICONS[name]}</svg>')
    r = QSvgRenderer(svg.encode())
    pm = QPixmap(size * dpr, size * dpr)
    pm.fill(Qt.transparent)
    p = QPainter(pm)
    r.render(p)
    p.end()
    pm.setDevicePixelRatio(dpr)
    return pm


@lru_cache(maxsize=512)
def icon(name, color, size=20):
    return QIcon(pix(name, color, size))


APP_ICON_SVG = """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 64 64">
<defs><linearGradient id="g" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="#7b9bff"/><stop offset="1" stop-color="#3ee0c0"/></linearGradient></defs>
<rect x="2" y="2" width="60" height="60" rx="16" fill="url(#g)"/>
<g fill="none" stroke="#0d1017" stroke-width="4" stroke-linecap="round" stroke-linejoin="round">
<path d="M12 34h40"/><path d="M16.5 17.5 12 34v10a4 4 0 0 0 4 4h32a4 4 0 0 0 4-4V34l-4.5-16.5a4 4 0 0 0-3.9-3H20.4a4 4 0 0 0-3.9 3z"/>
<path d="M20 41h.1M27 41h.1"/></g></svg>"""


@lru_cache(maxsize=1)
def app_icon():
    ic = QIcon()
    for s in (16, 32, 48, 64, 128):
        pm = QPixmap(s, s)
        pm.fill(Qt.transparent)
        p = QPainter(pm)
        QSvgRenderer(APP_ICON_SVG.encode()).render(p)
        p.end()
        ic.addPixmap(pm)
    return ic


def qss():
    t = T
    return f"""
* {{ font-family: "Inter","Segoe UI","Noto Sans","Cantarell","Microsoft YaHei UI","Yu Gothic UI","Malgun Gothic",sans-serif; font-size: 13px; color:{t['text']}; }}
QMainWindow, QWidget#root {{ background:{t['bg']}; }}
QWidget#page, QScrollArea, QScrollArea > QWidget > QWidget {{ background:transparent; }}
QScrollArea {{ border:none; }}
QLabel {{ background:transparent; }}
QLabel#h1 {{ font-size:26px; font-weight:700; }}
QLabel#h3 {{ font-size:15px; font-weight:650; }}
QLabel#big {{ font-size:26px; font-weight:700; }}
QLabel#big2 {{ font-size:21px; font-weight:700; }}
QLabel#muted {{ color:{t['muted']}; }}
QLabel#small {{ color:{t['muted']}; font-size:12px; }}
QLabel#logo {{ font-size:17px; font-weight:700; }}
QFrame#sidebar {{ background:{t['surface']}; border-right:1px solid {t['border']}; }}
QFrame#card {{ background:{t['card']}; border:1px solid {t['border']}; border-radius:16px; }}
QFrame#card[hot="true"] {{ border:1px solid {rgba('bad', .55)}; }}
QFrame#row {{ background:{t['card2']}; border-radius:12px; }}
QFrame#sep {{ background:{t['border']}; max-height:1px; min-height:1px; }}
QFrame#banner {{ background:{rgba('bad', .13)}; border:1px solid {rgba('bad', .5)}; border-radius:12px; }}
QFrame#pill {{ background:{rgba('accent', .14)}; border-radius:10px; }}
QPushButton {{ background:{t['card2']}; border:1px solid {t['border']}; border-radius:10px; padding:7px 14px; font-weight:500; }}
QPushButton:hover {{ border-color:{t['accent']}; }}
QPushButton:pressed {{ background:{t['border']}; }}
QPushButton:disabled {{ color:{t['muted']}; }}
QPushButton::menu-indicator {{ image:none; width:0; }}
QPushButton#primary {{ background:{t['accent']}; color:#ffffff; border:none; font-weight:600; }}
QPushButton#primary:hover {{ background:{t['accent2']}; color:#0d1017; }}
QPushButton#danger {{ background:{rgba('bad', .14)}; color:{t['bad']}; border:1px solid {rgba('bad', .4)}; }}
QPushButton#danger:hover {{ background:{rgba('bad', .25)}; border-color:{t['bad']}; }}
QPushButton#ghost {{ background:transparent; border:none; padding:6px 8px; }}
QPushButton#ghost:hover {{ background:{t['card2']}; }}
QPushButton#nav {{ text-align:left; padding:11px 14px; border:none; background:transparent; border-radius:11px; color:{t['muted']}; font-weight:500; }}
QPushButton#nav:hover {{ background:{t['card2']}; color:{t['text']}; }}
QPushButton#nav:checked {{ background:{rgba('accent', .15)}; color:{t['accent']}; font-weight:650; }}
QPushButton#seg {{ background:transparent; border:1px solid {t['border']}; border-radius:10px; padding:7px 16px; color:{t['muted']}; }}
QPushButton#seg:hover {{ color:{t['text']}; border-color:{t['accent']}; }}
QPushButton#seg:checked {{ background:{rgba('accent', .16)}; border-color:{t['accent']}; color:{t['accent']}; font-weight:650; }}
QLineEdit {{ background:{t['card2']}; border:1px solid {t['border']}; border-radius:10px; padding:7px 10px; }}
QLineEdit:focus {{ border-color:{t['accent']}; }}
QToolTip {{ background:{t['card2']}; color:{t['text']}; border:1px solid {t['border']}; padding:6px 8px; border-radius:8px; }}
QMenu {{ background:{t['card']}; border:1px solid {t['border']}; border-radius:10px; padding:6px; }}
QMenu::item {{ padding:8px 20px 8px 14px; border-radius:7px; }}
QMenu::item:selected {{ background:{rgba('accent', .18)}; }}
QMenu::separator {{ height:1px; background:{t['border']}; margin:5px 8px; }}
QListWidget {{ background:transparent; border:none; outline:0; }}
QProgressBar {{ background:{t['track']}; border:none; border-radius:2px; max-height:4px; min-height:4px; }}
QProgressBar::chunk {{ background:{t['accent']}; border-radius:2px; }}
QSplitter::handle {{ background:transparent; width:10px; }}
QScrollBar:vertical {{ background:transparent; width:12px; margin:2px; }}
QScrollBar::handle:vertical {{ background:{t['border']}; border-radius:4px; min-height:36px; }}
QScrollBar::handle:vertical:hover {{ background:{t['muted']}; }}
QScrollBar:horizontal {{ background:transparent; height:12px; margin:2px; }}
QScrollBar::handle:horizontal {{ background:{t['border']}; border-radius:4px; min-width:36px; }}
QScrollBar::add-line, QScrollBar::sub-line {{ width:0; height:0; }}
QScrollBar::add-page, QScrollBar::sub-page {{ background:transparent; }}
QSlider::groove:horizontal {{ height:6px; background:{t['track']}; border-radius:3px; }}
QSlider::sub-page:horizontal {{ background:{t['accent']}; border-radius:3px; }}
QSlider::handle:horizontal {{ background:#ffffff; border:2px solid {t['accent']}; width:14px; height:14px; margin:-6px 0; border-radius:9px; }}
QMessageBox, QDialog {{ background:{t['card']}; }}
"""
