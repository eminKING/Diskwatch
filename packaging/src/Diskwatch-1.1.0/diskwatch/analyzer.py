
import functools
import html
import os
import time

from PySide6.QtCore import QRectF, QSize, Qt, QTimer, Signal
from PySide6.QtGui import QFont, QFontMetrics, QGuiApplication, QKeySequence, QPainter, QShortcut
from PySide6.QtWidgets import (QAbstractItemView, QButtonGroup, QFileDialog, QFrame, QHBoxLayout, QLabel,
                               QListWidget, QListWidgetItem, QMenu, QMessageBox, QProgressBar, QPushButton,
                               QScrollArea, QSplitter, QStackedWidget, QStyle, QStyledItemDelegate,
                               QVBoxLayout, QWidget)

from .common import cat_names, label, open_dir
from .events import Event, store
from .i18n import fmt_date, fmt_int, nt, tr
from .safeops import DeleteTask, protected_reason
from .scanner import CAT_KEYS, ScanTask, display_name, in_tree, remove_path
from .theme import T, bus, col, human, icon
from .treemap import Treemap, tile_color
from .widgets import card


def short_time_pct(frac):
    return f"{frac * 100:.1f}%"


class RowDelegate(QStyledItemDelegate):


    def sizeHint(self, option, index):
        return QSize(0, 50)

    def paint(self, p, option, index):
        node, color = index.data(Qt.UserRole), index.data(Qt.UserRole + 1)
        if node is None:
            return
        p.save()
        p.setRenderHint(QPainter.Antialiasing)
        r = QRectF(option.rect).adjusted(2, 2, -2, -2)
        _bg(p, option, r)
        p.setBrush(color)
        p.setPen(Qt.NoPen)
        p.drawRoundedRect(QRectF(r.x() + 8, r.y() + 10, 8, 8), 3, 3)
        f = QFont(option.font)
        f.setPixelSize(13)
        f.setBold(True)
        p.setFont(f)
        fm = QFontMetrics(f)
        size_txt = human(node.size)
        sw = fm.horizontalAdvance(size_txt) + 6
        p.setPen(col("text"))
        name = ("📁 " if node.kind == "dir" else "") + display_name(node)
        p.drawText(QRectF(r.x() + 24, r.y() + 3, r.width() - sw - 32, 22), Qt.AlignVCenter | Qt.AlignLeft,
                   fm.elidedText(name, Qt.ElideMiddle, int(r.width() - sw - 36)))
        p.drawText(QRectF(r.right() - sw - 8, r.y() + 3, sw, 22), Qt.AlignVCenter | Qt.AlignRight, size_txt)
        total = index.data(Qt.UserRole + 2) or 1
        frac = min(node.size / total, 1.0)
        bar = QRectF(r.x() + 24, r.y() + 29, r.width() - 36, 5)
        p.setPen(Qt.NoPen)
        p.setBrush(col("track"))
        p.drawRoundedRect(bar, 2.5, 2.5)
        p.setBrush(color)
        p.drawRoundedRect(QRectF(bar.x(), bar.y(), max(bar.width() * frac, 4), 5), 2.5, 2.5)
        f.setBold(False)
        f.setPixelSize(11)
        p.setFont(f)
        p.setPen(col("muted"))
        sub = short_time_pct(frac) + (" · " + nt("files", node.count) if node.kind == "dir" and node.count else "")
        p.drawText(QRectF(r.x() + 24, r.y() + 33, r.width() - 36, 14), Qt.AlignLeft | Qt.AlignVCenter, sub)
        p.restore()


def _bg(p, option, r):
    if option.state & QStyle.State_Selected:
        p.setBrush(col("accent", .20))
    elif option.state & QStyle.State_MouseOver:
        p.setBrush(col("card2"))
    else:
        return
    p.setPen(Qt.NoPen)
    p.drawRoundedRect(r, 10, 10)


class FileDelegate(QStyledItemDelegate):


    def sizeHint(self, option, index):
        return QSize(0, 56)

    def paint(self, p, option, index):
        node = index.data(Qt.UserRole)
        if node is None:
            return
        p.save()
        p.setRenderHint(QPainter.Antialiasing)
        r = QRectF(option.rect).adjusted(2, 2, -2, -2)
        _bg(p, option, r)
        p.setBrush(tile_color(node.cat))
        p.setPen(Qt.NoPen)
        p.drawRoundedRect(QRectF(r.x() + 8, r.y() + 12, 8, 8), 3, 3)
        f = QFont(option.font)
        f.setPixelSize(13)
        f.setBold(True)
        p.setFont(f)
        fm = QFontMetrics(f)
        size_txt = human(node.size)
        sw = max(fm.horizontalAdvance(size_txt), 70) + 8
        p.setPen(col("text"))
        p.drawText(QRectF(r.x() + 24, r.y() + 4, r.width() - sw - 36, 22), Qt.AlignVCenter | Qt.AlignLeft,
                   fm.elidedText(node.name, Qt.ElideMiddle, int(r.width() - sw - 40)))
        p.drawText(QRectF(r.right() - sw - 8, r.y() + 4, sw, 22), Qt.AlignVCenter | Qt.AlignRight, size_txt)
        f.setBold(False)
        f.setPixelSize(11)
        p.setFont(f)
        fm2 = QFontMetrics(f)
        p.setPen(col("muted"))
        p.drawText(QRectF(r.x() + 24, r.y() + 28, r.width() - sw - 36, 18), Qt.AlignVCenter | Qt.AlignLeft,
                   fm2.elidedText(os.path.dirname(node.path), Qt.ElideMiddle, int(r.width() - sw - 40)))
        p.drawText(QRectF(r.right() - sw - 8, r.y() + 28, sw, 18), Qt.AlignVCenter | Qt.AlignRight,
                   fmt_date(node.mtime) if node.mtime else "")
        p.restore()


class TypeRow(QFrame):

    clicked = Signal(int)

    def __init__(self, idx, name, size, count, frac):
        super().__init__()
        self.setObjectName("row")
        self.idx, self.frac = idx, frac
        self.setCursor(Qt.PointingHandCursor)
        self.setFixedHeight(64)
        self.name, self.size, self.count = name, size, count

    def mousePressEvent(self, e):
        self.clicked.emit(self.idx)

    def paintEvent(self, e):
        super().paintEvent(e)
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        c = tile_color(self.idx)
        w = self.width()
        f = QFont(self.font())
        f.setPixelSize(14)
        f.setBold(True)
        p.setFont(f)
        p.setPen(col("text"))
        p.drawText(QRectF(18, 8, w - 150, 22), Qt.AlignVCenter | Qt.AlignLeft, self.name)
        p.drawText(QRectF(w - 140, 8, 124, 22), Qt.AlignVCenter | Qt.AlignRight, human(self.size))
        f.setBold(False)
        f.setPixelSize(11)
        p.setFont(f)
        p.setPen(col("muted"))
        p.drawText(QRectF(18, 36, w - 40, 14), Qt.AlignVCenter | Qt.AlignLeft,
                   f"{short_time_pct(self.frac)} · {nt('files', self.count)}")
        bar = QRectF(18, 54, w - 36, 5)
        p.setPen(Qt.NoPen)
        p.setBrush(col("track"))
        p.drawRoundedRect(bar, 2.5, 2.5)
        p.setBrush(c)
        p.drawRoundedRect(QRectF(bar.x(), bar.y(), max(bar.width() * self.frac, 4), 5), 2.5, 2.5)


def _list(delegate, multi=True):
    l = QListWidget()
    l.setMouseTracking(True)
    l.setItemDelegate(delegate)
    l.setVerticalScrollMode(QListWidget.ScrollPerPixel)
    l.setSelectionMode(QAbstractItemView.ExtendedSelection if multi else QAbstractItemView.SingleSelection)
    l.setContextMenuPolicy(Qt.CustomContextMenu)
    return l


class Analyzer(QWidget):
    def __init__(self, cfg):
        super().__init__()
        self.cfg, self.stack, self.task, self.tasks, self.scan_id = cfg, [], None, set(), 0
        self.mounts, self.top, self.cats, self.cnts = [], [], [0] * len(CAT_KEYS), [0] * len(CAT_KEYS)
        self.tsel, self.cat_filter, self.sort, self.stale, self.dtask = None, None, "size", False, None
        self._pending = {}
        v = QVBoxLayout(self)
        v.setContentsMargins(32, 28, 32, 20)
        v.setSpacing(10)
        v.addWidget(label(tr("Disk analysis"), "h1"))


        bar = QHBoxLayout()
        bar.setSpacing(8)
        self.b_up = QPushButton()
        self.b_up.setToolTip(tr("Up one level"))
        self.b_up.clicked.connect(self.up)
        self.b_disk = QPushButton("  " + tr("Disk"))
        self.menu = QMenu(self)
        self.b_disk.setMenu(self.menu)
        self.b_pick = QPushButton("  " + tr("Folder…"))
        self.b_pick.clicked.connect(self.pick)
        self.b_re = QPushButton()
        self.b_re.setToolTip(tr("Rescan"))
        self.b_re.clicked.connect(self.rescan)
        self.crumb = QLabel()
        self.crumb.setTextFormat(Qt.RichText)
        self.crumb.linkActivated.connect(self.crumb_click)
        self.crumb.setMinimumWidth(80)
        for w in (self.b_up, self.b_disk, self.b_pick):
            bar.addWidget(w)
        bar.addWidget(self.crumb, 1)
        bar.addWidget(self.b_re)
        v.addLayout(bar)
        self.prog = QProgressBar()
        self.prog.setRange(0, 0)
        self.prog.setTextVisible(False)
        self.prog.hide()
        self.status = label("", "small")
        v.addWidget(self.prog)
        v.addWidget(self.status)


        seg = QHBoxLayout()
        seg.setSpacing(8)
        self.grp = QButtonGroup(self)
        self.segs = []
        for i, name in enumerate((tr("Map"), tr("Largest files"), tr("File types"))):
            b = QPushButton(name)
            b.setObjectName("seg")
            b.setCheckable(True)
            b.setCursor(Qt.PointingHandCursor)
            self.grp.addButton(b, i)
            seg.addWidget(b)
            self.segs.append(b)
        self.segs[0].setChecked(True)
        self.grp.idClicked.connect(self.set_view)
        seg.addStretch()
        v.addLayout(seg)

        self.pages = QStackedWidget()
        v.addWidget(self.pages, 1)
        self._build_map()
        self._build_top()
        self._build_types()


        self.info = QLabel()
        self.info.setObjectName("muted")
        self.info.setTextFormat(Qt.RichText)
        self.info.setWordWrap(True)
        self.info.setMinimumWidth(100)
        v.addWidget(self.info)
        act = QHBoxLayout()
        act.setSpacing(8)
        act.addStretch()
        self.b_open = QPushButton("  " + tr("Show in file manager"))
        self.b_open.clicked.connect(self.open_sel)
        self.b_copy = QPushButton("  " + tr("Copy path"))
        self.b_copy.clicked.connect(self.copy_sel)
        self.b_trash = QPushButton("  " + tr("Move to trash"))
        self.b_trash.clicked.connect(lambda: self.ask_delete(False))
        self.b_del = QPushButton("  " + tr("Delete permanently"))
        self.b_del.setObjectName("danger")
        self.b_del.clicked.connect(lambda: self.ask_delete(True))
        for b in (self.b_open, self.b_copy, self.b_trash, self.b_del):
            act.addWidget(b)
        v.addLayout(act)

        for w in (self.lst, self.lst2):
            QShortcut(QKeySequence(Qt.Key_Delete), w, activated=lambda: self.ask_delete(False), context=Qt.WidgetShortcut)
            QShortcut(QKeySequence(Qt.SHIFT | Qt.Key_Delete), w, activated=lambda: self.ask_delete(True), context=Qt.WidgetShortcut)

        self.timer = QTimer(self)
        self.timer.setInterval(120)
        self.timer.timeout.connect(self.tick)
        bus.theme_changed.connect(self.retheme)
        self.retheme()
        self.update_bar()


    def _build_map(self):
        sp = QSplitter(Qt.Horizontal)
        self.tree = Treemap()
        self.tree.selected.connect(self.on_tree_select)
        self.tree.activated.connect(self.drill)
        self.tree.context.connect(self.menu_for)
        left = card()
        lv = QVBoxLayout(left)
        lv.setContentsMargins(8, 8, 8, 8)
        lv.addWidget(self.tree)
        right = card()
        rv = QVBoxLayout(right)
        rv.setContentsMargins(10, 12, 10, 10)
        self.head = label("", "h3")
        self.head.setContentsMargins(8, 0, 8, 0)
        rv.addWidget(self.head)
        self.lst = _list(RowDelegate())
        self.lst.itemSelectionChanged.connect(self.on_list_select)
        self.lst.itemDoubleClicked.connect(lambda it: self.drill(it.data(Qt.UserRole)))
        self.lst.customContextMenuRequested.connect(functools.partial(self._ctx, lambda: self.lst))
        rv.addWidget(self.lst)
        right.setMinimumWidth(300)
        sp.addWidget(left)
        sp.addWidget(right)
        sp.setStretchFactor(0, 5)
        sp.setStretchFactor(1, 2)
        sp.setSizes([760, 340])
        self.pages.addWidget(sp)

    def _build_top(self):
        c = card()
        v = QVBoxLayout(c)
        v.setContentsMargins(12, 12, 12, 10)
        row = QHBoxLayout()
        row.setSpacing(8)
        self.b_cat = QPushButton("  " + tr("All types"))
        self.cat_menu = QMenu(self)
        self.b_cat.setMenu(self.cat_menu)
        self.b_sort = QPushButton()
        self.b_sort.clicked.connect(self.toggle_sort)
        b_all = QPushButton(tr("Select all"))
        b_all.clicked.connect(lambda: self.lst2.selectAll())
        self.top_note = label("", "small")
        row.addWidget(self.b_cat)
        row.addWidget(self.b_sort)
        row.addWidget(b_all)
        row.addStretch()
        row.addWidget(self.top_note)
        v.addLayout(row)
        self.lst2 = _list(FileDelegate())
        self.lst2.itemSelectionChanged.connect(self.update_bar)
        self.lst2.itemDoubleClicked.connect(lambda it: open_dir(it.data(Qt.UserRole).path))
        self.lst2.customContextMenuRequested.connect(functools.partial(self._ctx, lambda: self.lst2))
        v.addWidget(self.lst2)
        self.pages.addWidget(c)
        self._fill_cat_menu()
        self._sort_text()

    def _build_types(self):
        sc = QScrollArea()
        sc.setWidgetResizable(True)
        sc.setFrameShape(QFrame.NoFrame)
        body = QWidget()
        body.setObjectName("page")
        sc.setWidget(body)
        self.types_box = QVBoxLayout(body)
        self.types_box.setContentsMargins(0, 4, 8, 4)
        self.types_box.setSpacing(8)
        self.pages.addWidget(sc)

    def retheme(self):
        for b, n in ((self.b_up, "up"), (self.b_re, "refresh"), (self.b_disk, "drive"), (self.b_pick, "folder"),
                     (self.b_open, "folder"), (self.b_copy, "copy"), (self.b_cat, "list")):
            b.setIcon(icon(n, T["text"], 16))
        self.b_trash.setIcon(icon("trash", T["text"], 16))
        self.b_del.setIcon(icon("trash", T["bad"], 16))
        if self.stack:
            self.refresh()


    def adopt(self, o):
        """Перенос состояния при смене языка."""
        self.stack, self.top, self.cats, self.cnts = o.stack, o.top, o.cats, o.cnts
        self.mounts, self.stale = o.mounts, o.stale
        self.set_mounts(self.mounts, force=True)
        if self.stack:
            self.refresh()

    def set_mounts(self, mounts, force=False):
        if not force and [m.path for m in mounts] == [m.path for m in self.mounts]:
            return
        self.mounts = mounts
        self.menu.clear()
        for m in mounts:
            self.menu.addAction(tr("{path}   —   {used} of {total}", path=m.path, used=human(m.used), total=human(m.total)),
                                functools.partial(self.scan, m.path))
        self.menu.addSeparator()
        self.menu.addAction(tr("Home folder"), functools.partial(self.scan, os.path.expanduser("~")))

    def set_view(self, i):
        self.pages.setCurrentIndex(i)
        self.segs[i].setChecked(True)
        if i == 1:
            self.fill_top()
        elif i == 2:
            self.fill_types()
        self.update_bar()


    def scan(self, path, push=False):
        if not os.path.isdir(path):
            self.status.setText(tr("Folder is not accessible: {path}", path=path))
            return
        if self.task:
            self.task.cancel()
        self.scan_id += 1
        sid = self.scan_id
        t = ScanTask(path)
        self.task = t
        self.tasks.add(t)
        t.done.connect(lambda root, sid=sid, push=push: self.on_done(root, sid, push))
        t.finished.connect(functools.partial(self.tasks.discard, t))
        self.prog.show()
        self.timer.start()
        self.t0 = time.monotonic()
        t.start()

    def tick(self):
        if self.task:
            c = self.task.ctx
            self.status.setText(tr("Scanning… {files} · {size} · {path}", files=nt("files", c.files),
                                   size=human(c.bytes), path=c.cur[-70:]))

    def on_done(self, root, sid, push):
        if sid != self.scan_id:
            return
        self.timer.stop()
        self.prog.hide()
        c = self.task.ctx
        self.status.setText(tr("Done in {sec} s · {files} · {size}", sec=f"{time.monotonic() - self.t0:.1f}",
                               files=nt("files", c.files), size=human(root.size)))
        if not push or not self.stack:           # новый корень — обновляем статистику типов и топ
            self.top, self.cats, self.cnts = self.task.top, self.task.cats, self.task.cnts
            self.stale = False
        self.stack = self.stack + [root] if push and self.stack else [root]
        self.refresh()

    def rescan(self):
        if self.stack:
            self.scan(self.stack[-1].path)

    def pick(self):
        d = QFileDialog.getExistingDirectory(self, tr("Choose a folder"), os.path.expanduser("~"))
        if d:
            self.scan(d)

    def up(self):
        if len(self.stack) > 1:
            self.stack.pop()
            self.refresh()
        elif self.stack:
            p = os.path.dirname(self.stack[0].path.rstrip("/\\"))
            if p and p != self.stack[0].path:
                self.scan(p)

    def crumb_click(self, href):
        self.stack = self.stack[:int(href) + 1]
        self.refresh()

    def drill(self, node):
        if node is None or node.kind != "dir":
            return
        if node.children:
            self.stack.append(node)
            self.refresh()
        elif node.size > 0:
            self.scan(node.path, push=True)


    def refresh(self):
        node = self.stack[-1]
        self.tree.set_node(node)
        self.tsel = None
        self.head.setText(f"{node.name}  ·  {human(node.size)}")
        self.lst.clear()
        for i, ch in enumerate(node.children):
            it = QListWidgetItem()
            it.setData(Qt.UserRole, ch)
            it.setData(Qt.UserRole + 1, tile_color(i, ch.kind))
            it.setData(Qt.UserRole + 2, node.size)
            self.lst.addItem(it)
        parts = []
        for i, n in enumerate(self.stack):
            txt = html.escape(n.path if i == 0 else n.name)
            parts.append(f"<a href='{i}' style='color:{T['accent']};text-decoration:none'>{txt}</a>")
        self.crumb.setText(f"<span style='color:{T['muted']}'> › </span>".join(parts))
        if self.pages.currentIndex() == 1:
            self.fill_top()
        elif self.pages.currentIndex() == 2:
            self.fill_types()
        self.update_bar()


    def _fill_cat_menu(self):
        self.cat_menu.clear()
        self.cat_menu.addAction(tr("All types"), lambda: self.set_cat(None))
        for i, n in enumerate(cat_names()):
            self.cat_menu.addAction(n, functools.partial(self.set_cat, i))

    def set_cat(self, i):
        self.cat_filter = i
        self.b_cat.setText("  " + (tr("All types") if i is None else cat_names()[i]))
        self.fill_top()

    def toggle_sort(self):
        self.sort = "date" if self.sort == "size" else "size"
        self._sort_text()
        self.fill_top()

    def _sort_text(self):
        self.b_sort.setText(tr("Sorted by: size") if self.sort == "size" else tr("Sorted by: oldest first"))

    def fill_top(self):
        self.lst2.clear()
        if not self.stack:
            self.top_note.setText(tr("Scan a disk or folder first."))
            return
        prefix = self.stack[-1].path.rstrip("/\\") + os.sep
        rows = [n for n in self.top if n.path.startswith(prefix) and (self.cat_filter is None or n.cat == self.cat_filter)]
        rows.sort(key=(lambda n: -n.size) if self.sort == "size" else (lambda n: n.mtime))
        for n in rows:
            it = QListWidgetItem()
            it.setData(Qt.UserRole, n)
            self.lst2.addItem(it)
        self.top_note.setText(tr("{items} shown (the largest in this scan)", items=nt("files", len(rows))))


    def fill_types(self):
        while self.types_box.count():
            w = self.types_box.takeAt(0).widget()
            if w:
                w.deleteLater()
        total = sum(self.cats) or 1
        names = cat_names()
        if not self.stack:
            self.types_box.addWidget(label(tr("Scan a disk or folder first."), "muted"))
            self.types_box.addStretch()
            return
        self.types_box.addWidget(label(tr("What takes the space (whole scan). Click a type to see its largest files."), "muted", True))
        if self.stale:
            self.types_box.addWidget(label(tr("Statistics may be outdated after deleting folders. Rescan to refresh."), "small", True))
        for i in sorted(range(len(self.cats)), key=lambda k: -self.cats[k]):
            if self.cats[i] <= 0:
                continue
            r = TypeRow(i, names[i], self.cats[i], self.cnts[i], self.cats[i] / total)
            r.clicked.connect(self.show_type)
            self.types_box.addWidget(r)
        self.types_box.addStretch()

    def show_type(self, i):
        self.set_cat(i)
        self.set_view(1)


    def on_tree_select(self, n):
        self.tsel = n
        self.lst.blockSignals(True)
        self.lst.clearSelection()
        for i in range(self.lst.count()):
            if self.lst.item(i).data(Qt.UserRole) is n:
                self.lst.setCurrentRow(i)
                break
        self.lst.blockSignals(False)
        self.update_bar()

    def on_list_select(self):
        items = self.lst.selectedItems()
        self.tsel = None
        self.tree.set_selected(items[0].data(Qt.UserRole) if items else None)
        self.update_bar()

    def selection(self):
        i = self.pages.currentIndex()
        if i == 1:
            nodes = [it.data(Qt.UserRole) for it in self.lst2.selectedItems()]
        elif i == 0:
            nodes = [it.data(Qt.UserRole) for it in self.lst.selectedItems()]
            if not nodes and self.tsel is not None:
                nodes = [self.tsel]
        else:
            nodes = []
        return [n for n in nodes if n.path and n.kind in ("dir", "file")]

    def update_bar(self):
        nodes = self.selection()
        for b in (self.b_open, self.b_copy, self.b_trash, self.b_del):
            b.setEnabled(bool(nodes) and not (self.dtask and self.dtask.isRunning()))
        if not nodes:
            self.info.setText((tr("Click a tile to select it, double-click to open a folder. Right-click for actions."),
                               tr("Select files (Ctrl or Shift for several), then move them to the trash or delete them here."),
                               tr("Click a file type to see its largest files."))[self.pages.currentIndex()])
        elif len(nodes) == 1:
            n = nodes[0]
            self.info.setText(f"<b>{html.escape(n.name)}</b> — {human(n.size)} "
                              f"<span style='color:{T['muted']}'>{html.escape(n.path)}</span>")
        else:
            self.info.setText(f"<b>{nt('selected', len(nodes))}</b> — {human(sum(n.size for n in nodes))}")

    def _ctx(self, get, pos):
        lw = get()
        it = lw.itemAt(pos)
        if it:
            self.menu_for(it.data(Qt.UserRole), lw.viewport().mapToGlobal(pos))

    def menu_for(self, node, pos):
        if node is None:
            return
        if node.path and node.kind in ("dir", "file") and node not in self.selection():
            self.tsel = node
        m = QMenu(self)
        if node.kind == "dir":
            m.addAction(tr("Open in map"), lambda: self.drill(node))
        if node.path:
            m.addAction(tr("Show in file manager"), lambda: open_dir(node.path))
            m.addAction(tr("Copy path"), lambda: QGuiApplication.clipboard().setText(node.path))
            if node.kind == "dir":
                m.addAction(tr("Rescan this folder"), lambda: self.scan(node.path, push=True))
            if node.kind in ("dir", "file"):
                m.addSeparator()
                m.addAction(tr("Move to trash"), lambda: self.ask_delete(False, [node]))
                m.addAction(tr("Delete permanently"), lambda: self.ask_delete(True, [node]))
        m.exec(pos)

    def _path(self):
        n = self.selection()
        return n[0].path if n else (self.stack[-1].path if self.stack else None)

    def open_sel(self):
        p = self._path()
        if p:
            open_dir(p)

    def copy_sel(self):
        p = self._path()
        if p:
            QGuiApplication.clipboard().setText(p)


    @staticmethod
    def _dedupe(nodes):
        out = []
        for n in sorted(nodes, key=lambda n: len(n.path)):
            if not any(o.kind == "dir" and n.path.startswith(o.path.rstrip("/\\") + os.sep) for o in out):
                out.append(n)
        return out

    def ask_delete(self, permanent, nodes=None):
        if self.dtask and self.dtask.isRunning():
            return
        nodes = nodes or self.selection()
        if not nodes:
            return
        allowed = [n for n in nodes if not protected_reason(n.path)]
        blocked = len(nodes) - len(allowed)
        allowed = self._dedupe(allowed)
        if not allowed:
            QMessageBox.information(self, "DiskWatch", tr("Protected system location. DiskWatch will not remove it."))
            return
        shown = [n.path for n in allowed[:6]]
        more = len(allowed) - len(shown)
        body = "\n".join(shown) + ("\n" + tr("…and {items} more", items=nt("items", more)) if more > 0 else "")
        body += "\n\n" + tr("Total size: {size}", size=human(sum(n.size for n in allowed)))
        body += "\n\n" + (tr("This cannot be undone. The files will not go to the trash.") if permanent else
                          tr("Files stay in the trash until you empty it, so disk space will not be freed yet."))
        if blocked:
            body += "\n" + tr("{items} skipped: protected system location.", items=nt("items", blocked))
        box = QMessageBox(self)
        box.setIcon(QMessageBox.Warning)
        box.setWindowTitle("DiskWatch")
        box.setText((tr("Permanently delete {items}?") if permanent else tr("Move {items} to the trash?"))
                    .format(items=nt("items", len(allowed))))
        box.setInformativeText(body)
        ok = box.addButton(tr("Delete permanently") if permanent else tr("Move to trash"), QMessageBox.AcceptRole)
        cancel = box.addButton(tr("Cancel"), QMessageBox.RejectRole)
        box.setDefaultButton(cancel)
        box.exec()
        if box.clickedButton() is not ok:
            return
        self._pending = {n.path: n for n in allowed}
        self.dtask = DeleteTask([(n.path, n.size) for n in allowed], permanent)
        self.dtask.progress.connect(lambda i, n, p: self.status.setText(tr("Removing {cur} of {total}: {path}", cur=i + 1, total=n, path=p[-70:])))
        self.dtask.result.connect(self.on_deleted)
        self.prog.show()
        self.update_bar()
        self.dtask.start()

    def on_deleted(self, res):
        self.prog.hide()
        ok, failed, permanent = res["ok"], res["failed"], res["permanent"]
        freed = sum(s for _, s in ok)
        for path, _s in ok:
            n = self._pending.get(path)
            for i, root in enumerate(self.stack):
                if i == 0 or not in_tree(self.stack[0], root):
                    remove_path(root, path)
            if n is not None and n.kind == "file":
                self.cats[n.cat] = max(0, self.cats[n.cat] - n.size)
                self.cnts[n.cat] = max(0, self.cnts[n.cat] - 1)
            else:
                self.stale = True
            pre = path.rstrip("/\\") + os.sep
            self.top = [t for t in self.top if t.path != path and not t.path.startswith(pre)]
        if ok:
            store.add(Event(ts=time.time(), kind="action", action="delete" if permanent else "trash",
                            count=len(ok), size=freed, errors=len(failed)))
        self.status.setText(
            tr("Deleted {items}, freed {size}.", items=nt("items", len(ok)), size=human(freed)) if permanent else
            tr("Moved {items} to the trash ({size}). Space is freed after emptying the trash.",
               items=nt("items", len(ok)), size=human(freed)))
        if self.stack:
            self.refresh()
        self.update_bar()
        if failed:
            QMessageBox.warning(self, "DiskWatch", tr("Could not remove {items}:", items=nt("items", len(failed))) + "\n" +
                                "\n".join(p for p, _ in failed[:6]))

    def stop(self):
        if self.task:
            self.task.cancel()
        for t in list(self.tasks):
            t.wait(3000)
        if self.dtask:
            self.dtask.wait(3000)
