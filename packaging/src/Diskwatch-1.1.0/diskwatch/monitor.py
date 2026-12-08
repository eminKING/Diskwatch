
import collections
import os
import threading
import time
import traceback
from dataclasses import dataclass

import psutil
from PySide6.QtCore import QThread, Signal

from .events import Event, Writer

MB = 1024 * 1024
BURST_SECONDS = 2.5


@dataclass
class Mount:
    path: str
    device: str
    fstype: str
    total: int
    used: int
    free: int
    percent: float


@dataclass
class Sample:
    ts: float
    mounts: list
    w_bps: float
    r_bps: float


def list_mounts():

    parts = []
    for p in psutil.disk_partitions(all=False):
        if "cdrom" in p.opts or p.fstype in ("", "squashfs", "iso9660", "udf"):
            continue
        if p.device.startswith("/dev/loop") or p.mountpoint.startswith(("/snap", "/var/lib/snapd")):
            continue
        parts.append(p)
    canon_by_dev, alias = {}, {}
    for p in sorted(parts, key=lambda x: len(x.mountpoint)):
        canon_by_dev.setdefault(p.device, p.mountpoint)      # btrfs-подтома → один диск
        alias[p.mountpoint] = canon_by_dev[p.device]
    result = {}
    for p in parts:
        m = canon_by_dev[p.device]
        if m in result:
            continue
        try:
            u = psutil.disk_usage(m)
        except OSError:
            continue
        if u.total < 1024 * MB:
            continue
        result[m] = Mount(m, p.device, p.fstype, u.total, u.used, u.free, u.percent)
    return result, alias


def mount_of(path, alias):
    best = ""
    for m in alias:
        pm = m if m.endswith(os.sep) else m + os.sep
        if (path == m or path.startswith(pm)) and len(m) > len(best):
            best = m
    return alias.get(best)


class Monitor(QThread):
    sample = Signal(object)
    alert = Signal(object)

    def __init__(self, cfg):
        super().__init__()
        self.cfg = cfg
        self.paused = False
        self._stop = threading.Event()
        self.hist = collections.deque()
        self.cool = {}
        self.last_io = None

    def stop(self):
        self._stop.set()

    def run(self):
        while not self._stop.is_set():
            if not self.paused:
                try:
                    self.tick()
                except Exception:
                    traceback.print_exc()
            self._stop.wait(max(1.0, float(self.cfg.interval)))

    def tick(self):
        now = time.monotonic()
        mounts, alias = list_mounts()
        w = r = 0.0
        io = psutil.disk_io_counters()
        if io:
            if self.last_io:
                dt = max(now - self.last_io[0], 0.001)
                w = max(io.write_bytes - self.last_io[1], 0) / dt
                r = max(io.read_bytes - self.last_io[2], 0) / dt
            self.last_io = (now, io.write_bytes, io.read_bytes)
        self.sample.emit(Sample(time.time(), list(mounts.values()), w, r))

        self.hist.append((now, {k: m.free for k, m in mounts.items()}))
        keep = self.cfg.window + self.cfg.interval
        while len(self.hist) > 2 and now - self.hist[1][0] >= self.cfg.window:
            self.hist.popleft()
        while self.hist and now - self.hist[0][0] > keep * 2:
            self.hist.popleft()

        t0, old = self.hist[0]
        dt = now - t0
        if dt < max(3.0, self.cfg.interval * 1.5):
            return
        ignored = set(filter(None, str(self.cfg.ignored).split("|")))
        for path, m in mounts.items():
            if now < self.cool.get(path, 0):
                continue
            delta = old.get(path, m.free) - m.free
            rate = delta / dt
            kind = None
            if path in ignored:
                continue
            if rate * 60 >= self.cfg.growth_mb_min * MB:
                kind = "growth"
            elif m.percent >= self.cfg.used_percent:
                kind = "low"
            if not kind:
                continue
            writers, restricted = self.sample_writers(path, alias)
            self.cool[path] = time.monotonic() + self.cfg.cooldown_min * 60
            eta = m.free / rate if kind == "growth" and rate > 0 else 0.0
            if kind == "growth":
                sev = "crit" if (0 < eta < 600 or m.percent >= 95) else "warn" if (0 < eta < 3600 or m.percent >= 85) else "info"
            else:
                sev = "crit" if m.percent >= 97 else "warn"
            self.alert.emit(Event(
                ts=time.time(), kind=kind, severity=sev, mount=path, free=m.free, total=m.total,
                percent=m.percent, delta=max(delta, 0), rate=rate, window=dt, eta=eta,
                limit=self.cfg.growth_mb_min if kind == "growth" else self.cfg.used_percent,
                writers=writers, restricted=restricted))

    # ---- «залп»: кто пишет прямо сейчас
    def snapshot(self):
        procs, denied = {}, 0
        for p in psutil.process_iter(["name"]):
            try:
                procs[p.pid] = (p.info["name"] or "?", p.io_counters().write_bytes)
            except psutil.AccessDenied:
                denied += 1
            except (psutil.Error, AttributeError, OSError):
                pass
        return procs, denied

    def sample_writers(self, mount, alias):
        a, denied = self.snapshot()
        self._stop.wait(BURST_SECONDS)
        b, _ = self.snapshot()
        dt = BURST_SECONDS
        rows = sorted(((wb - a[pid][1], pid, name) for pid, (name, wb) in b.items()
                       if pid in a and wb - a[pid][1] >= 256 * 1024), reverse=True)
        writers = []
        for d, pid, name in rows[:8]:
            w = Writer(pid, name, "", d, d / dt)
            try:
                p = psutil.Process(pid)
                w.cmdline = " ".join(p.cmdline())[:240]
                files = []
                for f in p.open_files():
                    if mount_of(f.path, alias) == mount:
                        try:
                            files.append((f.path, os.stat(f.path).st_size))
                        except OSError:
                            pass
                files.sort(key=lambda x: -x[1])
                w.files, w.on_mount = [list(x) for x in files[:4]], bool(files)
            except (psutil.Error, OSError):
                pass
            writers.append(w)
        writers.sort(key=lambda w: (not w.on_mount, -w.written))
        return writers[:4], (denied > 0 and not writers)
