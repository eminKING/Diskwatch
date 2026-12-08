# DiskWatch 1.1

A powerful and lightweight open-source (MIT) disk monitor for **Linux** and **Windows**: tells you **what's filling up your disk**,
shows **what's taking up space**, and lets you **safely delete** unwanted files right inside the app.

## Features
- **Events** — list + detailed breakdown of each alert: what happened (in plain language), why it triggered
  (threshold and measurement), time until disk full, who's writing (process, files), and what to do.
  History is stored on disk. Your actions (pausing/killing a process, deletion) are also logged.
- **Analysis** — three views: **Map** (treemap), **Largest Files** (filter by type, sort by size/date),
  **File Types** (videos, archives, VMs…).
- **In-app deletion** — move to trash or delete permanently, with confirmation and size display; Delete / Shift+Delete.
  System paths (`/usr`, `/etc`, `C:\Windows`…) are protected. Uses freedesktop-compliant trash (Linux) / system Recycle Bin (Windows).
- **Overview** — usage rings, trend ("growing +X/min, full in …"), live charts, cache cleanup tips.
- **11 languages**: English, Русский, Español, Deutsch, Français, Português (Brasil), Italiano, 简体中文, 日本語, 한국어, Türkçe.
  Switch on the fly in Settings; system language is detected automatically.
- Dark/light theme, system tray, autostart, selectable monitored drives, single-instance mode.

## Installation & Launch
Arch / CachyOS (lightest method — uses system Qt/Python, package < 1 MB):
```
sudo pacman -S python-pyside6 python-psutil xcb-util-cursor
python -m diskwatch                      # from the project directory
# or as a package:  cd packaging && makepkg -si
```
Any OS: `pip install -r requirements.txt && python -m diskwatch`  (`--tray`, `--test-alert`)

## Building a Standalone Version
```
pip install pyinstaller
python build.py --archive     # Linux: dist/DiskWatch-linux.tar.xz, Windows: dist/DiskWatch-windows.zip
```
`build.py` strips unused Qt components and **checks dependencies** (`ldd`) so nothing breaks.
Measured on Linux: 171 MB → 120 MB unpacked, archive ≈ 32 MB (most of the size is Qt and ICU data ≈ 31 MB).
The Windows build is noticeably smaller (Qt comes without ICU there) — run `build.py` on Windows or via GitHub Actions.

## Performance
- Idle: only `statvfs` once every 3 s (≈ 0.2 ms). Processes are scanned in a single burst only when an alert triggers.
- Scanner: thread pool + `os.scandir`, actual disk usage (`st_blocks`), hard links counted once, bounded memory.
  ~100k files ≈ 2 s.

## Translations
All strings are located in `diskwatch/i18n/<code>.py`. Validation: `python tools/check_translations.py`.
To add a language: copy the `en` keys into a new module and add it to `LANGS`/`LOCALES` in `i18n/__init__.py`.

## Limitations
- Other users' processes are visible only when running as root/administrator. Your own processes are always visible.
- Moving files to the trash **does not free up disk space** until the trash is emptied (the app warns about this).
- After deleting folders, file-type statistics are marked as outdated until a rescan is performed.

