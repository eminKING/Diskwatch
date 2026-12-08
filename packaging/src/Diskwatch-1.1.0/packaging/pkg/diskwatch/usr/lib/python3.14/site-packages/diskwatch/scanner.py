
import heapq
import os
import sys
import threading
from concurrent.futures import Future, ThreadPoolExecutor

import psutil
from PySide6.QtCore import QThread, Signal

from .i18n import nt

MB = 1024 * 1024
SMALL, PRUNE, KEEP = 1 * MB, 8 * MB, 120
IS_WIN = sys.platform.startswith("win")
PSEUDO = {"proc", "sysfs", "devtmpfs", "devpts", "tmpfs", "cgroup", "cgroup2", "securityfs",
          "debugfs", "tracefs", "configfs", "fusectl", "pstore", "bpf", "autofs", "mqueue",
          "hugetlbfs", "binfmt_misc", "efivarfs", "overlay", "squashfs", "ramfs"}
sys.setrecursionlimit(6000)


# категории файлов (индекс = порядок в интерфейсе)
CAT_KEYS = ("video", "audio", "images", "archives", "docs", "code", "apps", "vm", "other")
_EXT = {}
for _i, _exts in enumerate((
        "mp4 mkv avi mov webm wmv flv m4v mpg mpeg ts m2ts",
        "mp3 flac wav ogg m4a aac opus wma aiff",
        "jpg jpeg png gif webp bmp svg heic heif raw cr2 nef arw tif tiff psd xcf ico",
        "zip tar gz xz bz2 7z rar zst lz4 tgz iso img dmg deb rpm cab",
        "pdf doc docx xls xlsx ppt pptx odt ods odp txt md epub mobi djvu csv rtf",
        "py js ts c cpp h hpp rs go java kt cs php rb sh json xml yml yaml html css sql log o a pyc class map",
        "exe dll so appimage msi apk bin sys dylib jar flatpak snap pak",
        "vdi vmdk qcow2 vhd vhdx ova vmem")):
    for _e in _exts.split():
        _EXT[_e] = _i
OTHER = len(CAT_KEYS) - 1
TOP_N = 300


def category(name):
    i = name.rfind(".")
    return _EXT.get(name[i + 1:].lower(), OTHER) if i > 0 else OTHER


class Node:
    __slots__ = ("name", "path", "kind", "size", "count", "children", "mtime", "cat")

    def __init__(self, name, path, kind, size=0, count=0, mtime=0.0, cat=OTHER):
        self.name, self.path, self.kind, self.size, self.count = name, path, kind, size, count
        self.mtime, self.cat = mtime, cat
        self.children = []


class _TS:
    """Состояние одного потока: счётчики без блокировок."""
    __slots__ = ("files", "bytes", "cs", "cn", "heap", "seq")

    def __init__(self):
        self.files = self.bytes = self.seq = 0
        self.cs = [0] * len(CAT_KEYS)
        self.cn = [0] * len(CAT_KEYS)
        self.heap = []


class Ctx:
    def __init__(self, skip):
        self.skip, self.cancel = skip, threading.Event()
        self.cur = ""
        self.links = set()
        self.local = threading.local()
        self.all = []

    def ts(self):
        t = getattr(self.local, "t", None)
        if t is None:
            t = self.local.t = _TS()
            self.all.append(t)
        return t

    @property
    def files(self):
        return sum(t.files for t in list(self.all))

    @property
    def bytes(self):
        return sum(t.bytes for t in list(self.all))

    def result(self):
        """(топ файлов, размеры категорий, количества категорий)."""
        cs, cn, heap = [0] * len(CAT_KEYS), [0] * len(CAT_KEYS), []
        for t in self.all:
            for i in range(len(cs)):
                cs[i] += t.cs[i]
                cn[i] += t.cn[i]
            heap.extend(t.heap)
        top = [n for _s, _q, n in heapq.nlargest(TOP_N, heap, key=lambda x: (x[0], x[1]))]
        return top, cs, cn


def on_disk(st):
    return st.st_blocks * 512 if hasattr(st, "st_blocks") else st.st_size


def skip_set(root):
    if IS_WIN:
        return set()
    parts = psutil.disk_partitions(all=True)

    def under(mp, base):
        return mp.startswith(base.rstrip("/") + "/")

    best = None
    for p in parts:
        if p.mountpoint == root or under(root, p.mountpoint):
            if best is None or len(p.mountpoint) > len(best.mountpoint):
                best = p
    root_dev = best.device if best else None
    return {p.mountpoint for p in parts
            if p.mountpoint != root and under(p.mountpoint, root)
            and (p.device != root_dev or p.fstype in PSEUDO)}


def _close(node, items, small, small_n):
    node.size = small + sum(i.size for i in items)
    node.count = small_n + sum(i.count for i in items)
    if node.size < PRUNE:
        return node
    if small_n:
        items.append(Node(str(small_n), "", "small", small, small_n))
    items.sort(key=lambda n: -n.size)
    if len(items) > KEEP:
        rest = items[KEEP:]
        items = items[:KEEP]
        items.append(Node(str(len(rest)), "", "other",
                          sum(i.size for i in rest), sum(i.count for i in rest)))
    node.children = items
    return node


def _entry(e, ctx, items, acc, on_dir):

    if e.is_symlink():
        return
    if e.is_dir(follow_symlinks=False):
        if e.path not in ctx.skip:
            items.append(on_dir(e.path))
        return
    st = e.stat(follow_symlinks=False)
    if st.st_nlink > 1 and not IS_WIN:
        k = (st.st_dev, st.st_ino)
        if k in ctx.links:
            return
        ctx.links.add(k)
    sz = on_disk(st)
    t = ctx.ts()
    t.files += 1
    t.bytes += sz
    cat = category(e.name)
    t.cs[cat] += sz
    t.cn[cat] += 1
    if sz >= SMALL:
        n = Node(e.name, e.path, "file", sz, 1, st.st_mtime, cat)
        items.append(n)
        t.seq += 1
        item = (sz, t.seq, n)
        if len(t.heap) < TOP_N:
            heapq.heappush(t.heap, item)
        elif sz > t.heap[0][0]:
            heapq.heapreplace(t.heap, item)
    else:
        acc[0] += sz
        acc[1] += 1


def _name(path):
    return os.path.basename(path.rstrip("/\\")) or path


def walk(path, ctx):
    node = Node(_name(path), path, "dir")
    items, acc = [], [0, 0]
    ctx.cur = path
    try:
        with os.scandir(path) as it:
            for e in it:
                if ctx.cancel.is_set():
                    break
                try:
                    _entry(e, ctx, items, acc, lambda p: walk(p, ctx))
                except OSError:
                    pass
    except OSError:
        pass
    return _close(node, items, acc[0], acc[1])


class ScanTask(QThread):
    done = Signal(object)

    def __init__(self, path):
        super().__init__()
        self.path = path
        self.ctx = Ctx(skip_set(path))

    def cancel(self):
        self.ctx.cancel.set()

    def _safe_walk(self, p):
        try:
            return walk(p, self.ctx)
        except Exception:
            return Node(_name(p), p, "dir")

    def _skeleton(self, path, depth, pool):

        ctx = self.ctx
        node = Node(_name(path), path, "dir")
        items, acc = [], [0, 0]
        ctx.cur = path

        def on_dir(p):
            if depth > 1:
                return self._skeleton(p, depth - 1, pool)
            return pool.submit(self._safe_walk, p)

        try:
            with os.scandir(path) as it:
                for e in it:
                    if ctx.cancel.is_set():
                        break
                    try:
                        _entry(e, ctx, items, acc, on_dir)
                    except OSError:
                        pass
        except OSError:
            pass

        def resolve():
            done = []
            for i in items:
                done.append(i.result() if isinstance(i, Future) else i() if callable(i) else i)
            return _close(node, done, acc[0], acc[1])
        return resolve

    def run(self):
        workers = min(16, (os.cpu_count() or 4) * 2)
        with ThreadPoolExecutor(max_workers=workers) as pool:
            root = self._skeleton(self.path, 3, pool)()
        if not self.ctx.cancel.is_set():
            root.name = root.path
            self.top, self.cats, self.cnts = self.ctx.result()
            self.done.emit(root)


def remove_path(node, path):

    for i, c in enumerate(node.children):
        if c.path and c.path == path:
            node.children.pop(i)
            node.size -= c.size
            node.count -= c.count
            return c.size, c.count
        if c.kind == "dir" and c.path and path.startswith(c.path.rstrip("/\\") + os.sep):
            r = remove_path(c, path)
            if r:
                node.size -= r[0]
                node.count -= r[1]
                return r
    return None


def in_tree(root, node):
    if root is node:
        return True
    return any(in_tree(c, node) for c in root.children if c.kind == "dir")


def display_name(n):

    if n.kind == "small":
        return nt("small_files", n.count)
    if n.kind == "other":
        return nt("more_items", int(n.name))
    return n.name
