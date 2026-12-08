
import os
import sys
from dataclasses import dataclass

from PySide6.QtCore import QThread, Signal

from .i18n import tr

IS_WIN = sys.platform.startswith("win")
MB = 1024 * 1024


@dataclass
class Spot:
    title: str
    path: str
    size: int
    cmd: str = ""


def candidates():
    h = os.path.expanduser("~")
    if IS_WIN:
        lad, ad = os.environ.get("LOCALAPPDATA", ""), os.environ.get("APPDATA", "")
        return [
            (tr("Temporary files"), os.environ.get("TEMP", ""), ""),
            (tr("Windows update cache"), r"C:\Windows\SoftwareDistribution\Download", ""),
            (tr("pip cache"), os.path.join(lad, "pip", "Cache"), "pip cache purge"),
            (tr("npm cache"), os.path.join(ad, "npm-cache"), "npm cache clean --force"),
            (tr("Browser cache (Edge)"), os.path.join(lad, "Microsoft", "Edge", "User Data", "Default", "Cache"), ""),
        ]
    return [
        (tr("User cache (~/.cache)"), os.path.join(h, ".cache"), ""),
        (tr("pacman package cache"), "/var/cache/pacman/pkg", "sudo paccache -rk1"),
        (tr("APT cache"), "/var/cache/apt/archives", "sudo apt clean"),
        (tr("systemd journal"), "/var/log/journal", "sudo journalctl --vacuum-size=300M"),
        (tr("Trash"), os.path.join(h, ".local/share/Trash"), ""),
        (tr("npm cache"), os.path.join(h, ".npm"), "npm cache clean --force"),
        (tr("Cargo cache"), os.path.join(h, ".cargo/registry"), "cargo cache -a"),
        (tr("Gradle cache"), os.path.join(h, ".gradle/caches"), ""),
        ("Docker", "/var/lib/docker", "docker system prune -a"),
        (tr("Flatpak data"), os.path.join(h, ".local/share/flatpak"), "flatpak uninstall --unused"),
    ]


def quick_size(path, cancel):
    total, stack = 0, [path]
    while stack and not cancel():
        d = stack.pop()
        try:
            with os.scandir(d) as it:
                for e in it:
                    try:
                        if e.is_symlink():
                            continue
                        if e.is_dir(follow_symlinks=False):
                            stack.append(e.path)
                        else:
                            st = e.stat(follow_symlinks=False)
                            total += st.st_blocks * 512 if hasattr(st, "st_blocks") else st.st_size
                    except OSError:
                        pass
        except OSError:
            pass
    return total


class CleanupScanner(QThread):
    found = Signal(object)
    finished_all = Signal()

    def __init__(self):
        super().__init__()
        self._cancel = False

    def cancel(self):
        self._cancel = True

    def run(self):
        for title, path, cmd in candidates():
            if self._cancel:
                return
            if path and os.path.isdir(path):
                size = quick_size(path, lambda: self._cancel)
                if size >= 50 * MB:
                    self.found.emit(Spot(title, path, size, cmd))
        self.finished_all.emit()
