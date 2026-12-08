
import os

from PySide6.QtCore import QSize, Qt, QUrl
from PySide6.QtGui import QDesktopServices, QFontMetrics, QPainter
from PySide6.QtWidgets import QFrame, QLabel, QScrollArea, QVBoxLayout, QWidget

from .i18n import tr


def label(text, name=None, wrap=False):
    l = QLabel(text)
    if name:
        l.setObjectName(name)
    l.setWordWrap(wrap)
    return l


class ElideLabel(QLabel):


    def __init__(self, text="", name=None):
        super().__init__(text)
        if name:
            self.setObjectName(name)
        self.full = text
        self.setToolTip(text)
        self.setTextInteractionFlags(Qt.TextSelectableByMouse)

    def minimumSizeHint(self):
        return QSize(40, super().minimumSizeHint().height())

    def paintEvent(self, _):
        p = QPainter(self)
        p.setPen(self.palette().color(self.foregroundRole()))
        p.drawText(self.rect(), Qt.AlignVCenter | Qt.AlignLeft,
                   QFontMetrics(self.font()).elidedText(self.full, Qt.ElideMiddle, self.width()))


def hline():
    f = QFrame()
    f.setObjectName("sep")
    return f


def open_dir(path):
    QDesktopServices.openUrl(QUrl.fromLocalFile(path if os.path.isdir(path) else os.path.dirname(path)))


def page_scroll(margins=(32, 28, 32, 28)):
    sc = QScrollArea()
    sc.setWidgetResizable(True)
    sc.setFrameShape(QFrame.NoFrame)
    body = QWidget()
    body.setObjectName("page")
    sc.setWidget(body)
    v = QVBoxLayout(body)
    v.setContentsMargins(*margins)
    v.setSpacing(18)
    return sc, v


def state_key(pct):
    return "bad" if pct >= 90 else "warn" if pct >= 75 else "accent"


def cat_names():
    """Названия категорий файлов в порядке scanner.CAT_KEYS."""
    return [tr("Videos"), tr("Audio"), tr("Images"), tr("Archives"), tr("Documents"),
            tr("Code and data"), tr("Programs"), tr("Virtual machines"), tr("Other")]
