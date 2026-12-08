
import os
import sys
import traceback

from PySide6.QtCore import QSettings

APP = "DiskWatch"
IS_WIN = sys.platform.startswith("win")

DEFAULTS = dict(
    interval=3,
    window=20,
    growth_mb_min=400,
    used_percent=92,
    cooldown_min=5,
    autostart=False,
    lang="",
    ignored="",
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


def _set_windows_autostart(on: bool, cmd: str):
    import winreg

    key_path = r"Software\Microsoft\Windows\CurrentVersion\Run"

    try:
        with winreg.OpenKey(
            winreg.HKEY_CURRENT_USER,
            key_path,
            0,
            winreg.KEY_SET_VALUE,
        ) as key:
            if on:
                winreg.SetValueEx(key, APP, 0, winreg.REG_SZ, cmd)
            else:
                try:
                    winreg.DeleteValue(key, APP)
                except FileNotFoundError:
                    pass
    except FileNotFoundError:
        if on:
            raise


def _set_linux_autostart(on: bool, cmd: str):
    directory = os.path.expanduser("~/.config/autostart")
    path = os.path.join(directory, "diskwatch.desktop")

    if on:
        os.makedirs(directory, exist_ok=True)
        with open(path, "w", encoding="utf-8") as fh:
            fh.write(
                "[Desktop Entry]\n"
                "Type=Application\n"
                "Name=DiskWatch\n"
                f"Exec={cmd}\n"
                "Icon=diskwatch\n"
                "Terminal=false\n"
            )
    elif os.path.exists(path):
        os.remove(path)


def set_autostart(on: bool):
    if getattr(sys, "frozen", False):
        cmd = f'"{sys.executable}" --tray'
    else:
        cmd = f'"{sys.executable}" -m diskwatch --tray'

    try:
        if IS_WIN:
            _set_windows_autostart(on, cmd)
        else:
            _set_linux_autostart(on, cmd)
    except Exception:
        traceback.print_exc()
