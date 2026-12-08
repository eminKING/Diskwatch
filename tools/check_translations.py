"""Проверка переводов: python tools/check_translations.py
Все tr()-ключи из кода должны быть во всех языках, плейсхолдеры {…} — совпадать, формы множественного числа — корректны."""
import importlib
import os
import sys
from string import Formatter

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from extract_strings import keys  # noqa: E402

from diskwatch.i18n import EN_PL, LANGS  # noqa: E402

UNITS = {"{n} B", "{n} KB", "{n} MB", "{n} GB", "{n} TB", "{n} PB", "{n} h", "{n} d"}


def ph(s):
    return {f[1] for f in Formatter().parse(s) if f[1]}


def main():
    tr_keys, _ = keys()
    need = set(tr_keys) | UNITS
    bad = 0
    for code, _name in LANGS:
        if code == "en":
            continue
        m = importlib.import_module(f"diskwatch.i18n.{code}")
        for k in sorted(need - set(m.S)):
            print(code, "MISSING:", k[:60]); bad += 1
        for k in sorted(set(m.S) - need):
            print(code, "UNUSED:", k[:60]); bad += 1
        for k, v in m.S.items():
            if k in need and ph(k) != ph(v):
                print(code, "PLACEHOLDERS:", k[:50], "->", v[:50]); bad += 1
        want = 3 if code == "ru" else 1 if code in ("zh", "ja", "ko", "tr") else 2
        for k in EN_PL:
            if k not in m.PL or len(m.PL[k]) != want:
                print(code, "PLURAL forms:", k); bad += 1
    print("OK" if not bad else f"{bad} problems")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
