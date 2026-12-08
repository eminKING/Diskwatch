#!/usr/bin/env python3
"""Лёгкая сборка DiskWatch (Linux/Windows): PyInstaller + вырезание неиспользуемых частей Qt.

    pip install pyinstaller
    python build.py            # собрать в dist/DiskWatch
    python build.py --archive  # + упаковать (tar.xz на Linux, zip на Windows)

Что вырезается (приложению не нужно, всё проверено запуском):
  QML/Quick/PDF/VirtualKeyboard, плагины изображений и TLS, тему GTK (тянет ~20 МБ GTK-библиотек),
  переводы Qt (у DiskWatch свои), программный OpenGL и d3dcompiler (Windows).
"""
import fnmatch
import glob
import os
import shutil
import subprocess
import sys
import tarfile
import zipfile

IS_WIN = sys.platform.startswith("win")
ROOT = os.path.dirname(os.path.abspath(__file__))
DIST = os.environ.get("DISKWATCH_DIST", os.path.join(ROOT, "dist"))
WORK = os.environ.get("DISKWATCH_WORK", os.path.join(ROOT, "build"))
OUT = os.path.join(DIST, "DiskWatch")

EXCLUDE_MODULES = [
    "PySide6.QtQml", "PySide6.QtQuick", "PySide6.QtQuickWidgets", "PySide6.QtPdf",
    "PySide6.QtWebEngineCore", "PySide6.QtMultimedia",
    "PySide6.Qt3DCore", "PySide6.QtCharts", "PySide6.QtSql", "PySide6.QtTest", "PySide6.QtXml",
    "ssl", "_ssl", "http", "email", "tkinter", "unittest", "pydoc", "doctest", "distutils", "lib2to3", "sqlite3", "xmlrpc", "test",
]

# маски файлов внутри PySide6/Qt (и рядом), которые удаляем
PRUNE = [
    "*/translations/*", "*/qml/*",
    "*/plugins/imageformats/*", "*/plugins/iconengines/*", "*/plugins/tls/*", "*/plugins/networkinformation/*",
    "*/plugins/generic/*", "*/plugins/egldeviceintegrations/*", "*/plugins/xcbglintegrations/*",
    "*/plugins/platformthemes/*qgtk3*", "*/plugins/platforminputcontexts/*virtualkeyboard*",
    "*/plugins/platforms/libqeglfs*", "*/plugins/platforms/libqlinuxfb*", "*/plugins/platforms/libqminimal*",
    "*/plugins/platforms/libqvnc*", "*/plugins/platforms/libqvkkhr*", "*/plugins/platforms/qminimal*", "*/plugins/platforms/qdirect2d*",
    "*Qt6Quick*", "*Qt6Qml*", "*Qt6Pdf*", "*Qt6VirtualKeyboard*", "*Qt6Designer*",
    "*opengl32sw*", "*d3dcompiler*",
]


def run(cmd):
    print("+", " ".join(cmd))
    subprocess.check_call(cmd, cwd=ROOT)


def size(path):
    t = 0
    for d, _, fs in os.walk(path):
        for f in fs:
            p = os.path.join(d, f)
            if not os.path.islink(p):
                t += os.path.getsize(p)
    return t


def mb(n):
    return f"{n / 1048576:.1f} MB"


def prune():
    removed = 0
    for d, _, fs in os.walk(OUT):
        for f in fs:
            p = os.path.join(d, f).replace("\\", "/")
            if any(fnmatch.fnmatch(p, m) for m in PRUNE):
                os.remove(p)
                removed += 1
    # пустые каталоги
    for d, _, _ in sorted(os.walk(OUT), key=lambda x: -len(x[0])):
        if not os.listdir(d):
            os.rmdir(d)
    # GTK и прочее, что тянула тема GTK (только Linux): удаляем, только если ничто оставшееся на них не ссылается
    return removed


def check_linux_deps():
    """ldd по всем оставшимся .so: не должно быть ссылок на удалённые библиотеки."""
    have = {os.path.basename(p) for p in glob.glob(OUT + "/**/*.so*", recursive=True)}
    libdirs = {os.path.dirname(p) for p in glob.glob(OUT + "/**/*.so*", recursive=True)}
    env = dict(os.environ, LD_LIBRARY_PATH=":".join(libdirs))
    missing = set()
    for p in glob.glob(OUT + "/**/*.so*", recursive=True):
        r = subprocess.run(["ldd", p], capture_output=True, text=True, env=env)
        for line in r.stdout.splitlines():
            if "not found" in line and not line.split()[0].startswith("libxcb-"):   # libxcb-* — системные
                missing.add(line.split()[0])
    return sorted(missing)


def drop_orphans_linux():
    """Удаляет библиотеки (GTK и т.п.), на которые больше никто не ссылается."""
    changed = True
    while changed:
        changed = False
        libs = {os.path.basename(p): p for p in glob.glob(OUT + "/_internal/*.so*")}
        needed = set()
        env = dict(os.environ, LD_LIBRARY_PATH=":".join({os.path.dirname(p) for p in glob.glob(OUT + "/**/*.so*", recursive=True)}))
        for p in glob.glob(OUT + "/**/*", recursive=True):
            if os.path.isfile(p) and (".so" in p or os.access(p, os.X_OK)):
                r = subprocess.run(["readelf", "-d", p], capture_output=True, text=True)
                for line in r.stdout.splitlines():
                    if "(NEEDED)" in line and "[" in line:
                        needed.add(line.split("[")[1].split("]")[0])
        keep_always = ("libpython", "libz", "libssl", "libcrypto", "libffi", "libbz2", "liblzma", "libexpat", "libmpdec", "libreadline")
        for name, p in libs.items():
            if name not in needed and not name.startswith(keep_always):
                os.remove(p)
                changed = True


def main():
    if os.path.isdir(DIST):
        shutil.rmtree(DIST)
    cmd = [sys.executable, "-m", "PyInstaller", "--noconfirm", "--windowed", "--onedir", "--name", "DiskWatch",
           "--distpath", DIST, "--workpath", WORK, "--specpath", WORK]
    if not IS_WIN:
        cmd.append("--strip")
    for m in EXCLUDE_MODULES:
        cmd += ["--exclude-module", m]
    cmd.append(os.path.join(ROOT, "run_diskwatch.py"))
    run(cmd)
    before = size(OUT)
    n = prune()
    if not IS_WIN:
        drop_orphans_linux()
        miss = check_linux_deps()
        if miss:
            print("ВНИМАНИЕ: не хватает библиотек:", miss)
            sys.exit(1)
    after = size(OUT)
    print(f"\nУдалено файлов: {n}. Размер: {mb(before)} -> {mb(after)}")
    if "--archive" in sys.argv:
        if IS_WIN:
            arc = os.path.join(DIST, "DiskWatch-windows.zip")
            with zipfile.ZipFile(arc, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as z:
                for d, _, fs in os.walk(OUT):
                    for f in fs:
                        p = os.path.join(d, f)
                        z.write(p, os.path.relpath(p, DIST))
        else:
            arc = os.path.join(DIST, "DiskWatch-linux.tar.xz")
            with tarfile.open(arc, "w:xz", preset=9) as t:
                t.add(OUT, arcname="DiskWatch")
        print("Архив:", arc, mb(os.path.getsize(arc)))


if __name__ == "__main__":
    main()
