
import os
import shutil
import stat
import sys

from PySide6.QtCore import QFile, QThread, Signal

IS_WIN = sys.platform.startswith("win")

_LINUX_SYSTEM = ("/bin", "/boot", "/dev", "/etc", "/lib", "/lib32", "/lib64", "/proc", "/root", "/run",
                 "/sbin", "/sys", "/usr", "/var/lib", "/snap")
_LINUX_TOP = ("/", "/home", "/opt", "/srv", "/mnt", "/media", "/var", "/tmp", "/usr/local")


def _norm(p):
    return os.path.normcase(os.path.abspath(p)).rstrip("\\/") or os.sep


def protected_reason(path):

    p = _norm(path)
    home = _norm(os.path.expanduser("~"))
    if p == _norm(os.sep):
        return "system"
    if p == home or p == os.path.dirname(home):
        return "home"
    if p.startswith(home + os.sep):       # внутри домашней папки удалять можно, кроме ключей
        rel = p[len(home) + 1:].split(os.sep)[0]
        return "system" if rel in (".ssh", ".gnupg") and p.count(os.sep) == home.count(os.sep) + 1 else None
    try:
        if os.path.ismount(path):
            return "mount"
    except OSError:
        pass
    if IS_WIN:
        win = [os.environ.get(k, "") for k in ("SystemRoot", "ProgramFiles", "ProgramFiles(x86)", "ProgramData")]
        for w in filter(None, win):
            w = _norm(w)
            if p == w or p.startswith(w + os.sep):
                return "system"
        if len(p) <= 3:
            return "mount"
        return None
    if p in _LINUX_TOP:
        return "system"
    for s in _LINUX_SYSTEM:
        if p == s or p.startswith(s + "/"):
            if s == "/var/lib" and p.count("/") > 2 and not p.startswith(("/var/lib/pacman", "/var/lib/apt/lists")):
                continue
            return "system"
    return None


def _trash_dir_for(path):

    home_trash = os.path.join(os.environ.get("XDG_DATA_HOME") or os.path.expanduser("~/.local/share"), "Trash")
    try:
        if os.stat(path, follow_symlinks=False).st_dev == os.stat(os.path.dirname(home_trash) if os.path.isdir(
                os.path.dirname(home_trash)) else os.path.expanduser("~")).st_dev:
            return home_trash, None
        top = os.path.abspath(path)
        while not os.path.ismount(top):
            top = os.path.dirname(top)
        t = os.path.join(top, f".Trash-{os.getuid()}")
        os.makedirs(t, mode=0o700, exist_ok=True)
        return t, top
    except OSError:
        return home_trash, None


def _linux_trash(path):
    import time
    from urllib.parse import quote
    trash, top = _trash_dir_for(path)
    files, info = os.path.join(trash, "files"), os.path.join(trash, "info")
    os.makedirs(files, mode=0o700, exist_ok=True)
    os.makedirs(info, mode=0o700, exist_ok=True)
    base = os.path.basename(path.rstrip("/"))
    name, i = base, 1
    while os.path.lexists(os.path.join(files, name)) or os.path.lexists(os.path.join(info, name + ".trashinfo")):
        i += 1
        name = f"{base}.{i}"
    stored = os.path.relpath(path, top) if top else os.path.abspath(path)
    with open(os.path.join(info, name + ".trashinfo"), "w", encoding="utf-8") as f:
        f.write("[Trash Info]\nPath=%s\nDeletionDate=%s\n" % (quote(stored), time.strftime("%Y-%m-%dT%H:%M:%S")))
    try:
        shutil.move(path, os.path.join(files, name))
    except Exception:
        os.remove(os.path.join(info, name + ".trashinfo"))
        raise
    return True


def move_to_trash(path):
    r = QFile.moveToTrash(path)
    if bool(r[0] if isinstance(r, tuple) else r):
        return True
    if not IS_WIN:
        try:
            return _linux_trash(path)
        except (OSError, shutil.Error):
            return False
    return False


def _rmtree(path):
    def fix(func, p, *_):
        try:
            os.chmod(p, stat.S_IWRITE | stat.S_IREAD | stat.S_IEXEC)
            func(p)
        except OSError:
            raise
    if sys.version_info >= (3, 12):
        shutil.rmtree(path, onexc=fix)
    else:
        shutil.rmtree(path, onerror=fix)


def remove_permanently(path):
    if os.path.islink(path) or not os.path.isdir(path):
        try:
            os.remove(path)
        except PermissionError:
            os.chmod(path, stat.S_IWRITE)
            os.remove(path)
    else:
        _rmtree(path)


class DeleteTask(QThread):
    progress = Signal(int, int, str)
    result = Signal(object)

    def __init__(self, items, permanent):
        super().__init__()
        self.items, self.permanent = items, permanent     # items: [(path, size)]

    def run(self):
        ok, failed = [], []
        for i, (path, size) in enumerate(self.items):
            self.progress.emit(i, len(self.items), path)
            try:
                if self.permanent:
                    remove_permanently(path)
                elif not move_to_trash(path):
                    raise OSError("trash")
                ok.append((path, size))
            except OSError as e:
                failed.append((path, str(e)))
        self.result.emit({"ok": ok, "failed": failed, "permanent": self.permanent})
