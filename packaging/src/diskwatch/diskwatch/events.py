
import json
import os
from dataclasses import asdict, dataclass, field, fields

from PySide6.QtCore import QObject, QStandardPaths, Signal

from .i18n import dur, fmt_num, human, nt, tr

MAX_EVENTS = 300


@dataclass
class Writer:
    pid: int
    name: str
    cmdline: str = ""
    written: int = 0
    rate: float = 0.0                 # байт/с
    files: list = field(default_factory=list)   # [[путь, размер]]
    on_mount: bool = False


@dataclass
class Event:
    ts: float
    kind: str                         # growth | low | action
    severity: str = "info"            # info | warn | crit
    mount: str = ""
    free: int = 0
    total: int = 0
    percent: float = 0.0
    delta: int = 0
    rate: float = 0.0                 # байт/с
    window: float = 0.0
    eta: float = 0.0                  # секунд до заполнения (0 — неизвестно)
    limit: float = 0.0                # порог, сработавший в момент события
    writers: list = field(default_factory=list)
    restricted: bool = False
    action: str = ""                  # pause|resume|terminate|trash|delete
    name: str = ""
    pid: int = 0
    count: int = 0
    size: int = 0
    errors: int = 0

    @staticmethod
    def from_dict(d):
        ws = [Writer(**{k: v for k, v in w.items() if k in Writer.__dataclass_fields__})
              for w in d.get("writers", [])]
        names = {f.name for f in fields(Event)}
        e = Event(**{k: v for k, v in d.items() if k in names and k != "writers"})
        e.writers = ws
        return e


class Store(QObject):
    added = Signal(object)
    cleared = Signal()

    def __init__(self):
        super().__init__()
        self.events, self.path = [], ""

    def load(self):
        d = QStandardPaths.writableLocation(QStandardPaths.AppDataLocation)
        os.makedirs(d, exist_ok=True)
        self.path = os.path.join(d, "events.jsonl")
        try:
            with open(self.path, encoding="utf-8") as f:
                for line in f:
                    try:
                        self.events.append(Event.from_dict(json.loads(line)))
                    except Exception:
                        pass
        except OSError:
            pass
        self.events = self.events[-MAX_EVENTS:]

    def add(self, ev):
        self.events.append(ev)
        if len(self.events) > MAX_EVENTS:
            self.events = self.events[-MAX_EVENTS:]
        try:
            with open(self.path, "a", encoding="utf-8") as f:
                f.write(json.dumps(asdict(ev), ensure_ascii=False) + "\n")
        except OSError:
            pass
        self.added.emit(ev)

    def clear(self):
        self.events = []
        try:
            open(self.path, "w").close()
        except OSError:
            pass
        self.cleared.emit()


store = Store()




def title(e):
    if e.kind == "growth":
        return tr("Disk “{mount}” is filling up fast", mount=e.mount)
    if e.kind == "low":
        return tr("Disk “{mount}” is almost full", mount=e.mount)
    a = e.action
    if a == "pause":
        return tr("You paused {name}", name=e.name)
    if a == "resume":
        return tr("You resumed {name}", name=e.name)
    if a == "terminate":
        return tr("You terminated {name}", name=e.name)
    if a == "trash":
        return tr("Moved {items} to the trash", items=nt("items", e.count))
    return tr("Permanently deleted {items}", items=nt("items", e.count))


def summary(e):
    if e.kind == "growth":
        return tr("+{amount} in {time} · about {rate}/min", amount=human(e.delta), time=dur(e.window),
                  rate=human(e.rate * 60))
    if e.kind == "low":
        return tr("{pct}% used · {free} left", pct=fmt_num(e.percent, 0), free=human(e.free))
    if e.action in ("trash", "delete"):
        return human(e.size)
    return tr("Process {name} (PID {pid})", name=e.name, pid=e.pid)


def severity_name(sev):
    return {"crit": tr("Critical"), "warn": tr("Warning")}.get(sev, tr("Info"))


def what_happened(e):
    """Список абзацев."""
    if e.kind == "growth":
        out = [tr("In the last {time}, the used space on “{mount}” grew by {amount} — about {rate} per minute.",
                  time=dur(e.window), mount=e.mount, amount=human(e.delta), rate=human(e.rate * 60)),
               tr("Some program is writing a lot of data to this disk right now. Typical causes: a big download, "
                  "video rendering or recording, a game or system update, a backup, or a log file that is growing "
                  "out of control.")]
        if 0 < e.eta < 7 * 86400:
            out.append(tr("If this continues, the disk will be full in about {eta}.", eta=dur(e.eta)))
        return out
    if e.kind == "low":
        return [tr("Only {free} is left on “{mount}”: the disk is {pct}% full ({used} of {total} used).",
                   free=human(e.free), mount=e.mount, pct=fmt_num(e.percent, 0),
                   used=human(e.total - e.free), total=human(e.total)),
                tr("When a disk is nearly full, the system slows down, updates fail and programs may be unable "
                   "to save files.")]
    return []


def why(e):
    if e.kind == "growth":
        return tr("DiskWatch warns you when a disk gains more than {limit} per minute. This disk gained {rate} "
                  "per minute, measured over {time}.", limit=human(e.limit * 1024 * 1024),
                  rate=human(e.rate * 60), time=dur(e.window))
    if e.kind == "low":
        return tr("DiskWatch warns you when a disk is more than {limit}% full. This disk is at {pct}%.",
                  limit=fmt_num(e.limit, 0), pct=fmt_num(e.percent, 0))
    return ""


def tips(e):
    if e.kind == "growth":
        return [tr("Pause the program that is writing (see above) to stop the growth, then check what it created."),
                tr("Open Analyze to see which folders and files take the most space."),
                tr("Delete or move what you no longer need: large files, old downloads, caches.")]
    if e.kind == "low":
        return [tr("Open Analyze to find the largest files and folders."),
                tr("Look at the suggestions in “Free up space” on the Overview page (caches, packages, logs)."),
                tr("Remember: files moved to the trash still take up space until you empty it.")]
    return []


def action_detail(e):
    a = e.action
    if a == "pause":
        return tr("Process {name} (PID {pid}) was suspended from DiskWatch. It keeps its memory and can be resumed.",
                  name=e.name, pid=e.pid)
    if a == "resume":
        return tr("Process {name} (PID {pid}) was resumed and continues to work.", name=e.name, pid=e.pid)
    if a == "terminate":
        return tr("Process {name} (PID {pid}) was asked to exit.", name=e.name, pid=e.pid)
    if a == "trash":
        s = tr("{size} was moved to the trash. The files still occupy disk space until you empty the trash.",
               size=human(e.size))
    else:
        s = tr("{size} of disk space was freed.", size=human(e.size))
    if e.errors:
        s += " " + tr("{items} could not be removed.", items=nt("items", e.errors))
    return s
