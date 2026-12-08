
import os
import sys
import traceback

from PySide6.QtCore import QSettings

APP = "DiskWatch"
IS_WIN = sys.platform.startswith("win")

DEFAULTS = dict(
    interval=3,          # период опроса дисков, сек
    window=20,           # окно для расчёта скорости заполнения, сек
    growth_mb_min=400,   # тревога: МБ/мин
    used_percent=92,     # тревога: % заполнения
    cooldown_min=5,      # не повторять тревогу по одному диску, мин
    autostart=False,
    lang="",
    ignored="",           # диски без тревог, через |
    dark=True,
    native_notify=True,
    close_to_tray=True,
)


class Config:
    def __init__(self):
        self.q = QSettings(APP, APP)
        for k, v in DEFAULTS.items():
            setattr(self, k, self.q.value(k, v, type=type(v)))

    def set(self, key, value):
        setattr(self, key, value)
        self.q.setValue(key, value)


def set_autostart(on: bool):
    if getattr(sys, "frozen", False):
        cmd = f'"{sys.executable}" --tray'
    else:
        cmd = f'"{sys.executable}" -m diskwatch --tray'
    try:
        if IS_WIN:
            import winreg
            k = winreg.OpenKey(winreg.HKEY_CURRENT_USER,
                               r"Software\Microsoft\Windows\CurrentVersion\Run",
                               0, winreg.KEY_SET_VALUE)
            if on:
                winreg.SetValueEx(k, APP, 0, winreg.REG_SZ, cmd)
            else:
                try:
                    winreg.DeleteValue(k, APP)
                except FileNotFoundError:
                    pass
        else:
            d = os.path.expanduser("~/.config/autostart")
            f = os.path.join(d, "diskwatch.desktop")
            if on:
                os.makedirs(d, exist_ok=True)
                with open(f, "w", encoding="utf-8") as fh:
                    fh.write("[Desktop Entry]\nType=Application\nName=DiskWatch\n"
                             f"Exec={cmd}\nIcon=diskwatch\nTerminal=false\n")
            elif os.path.exists(f):
                os.remove(f)
    except Exception:
        traceback.print_exc()
