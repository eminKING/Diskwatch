"""Минимальная система переводов: ключ = английский текст, значения — в модулях языков.

tr("text {x}", x=1)   — перевод + подстановка
nt("files", 5)        — склонение по числу («5 файлов»)
human(n) / dur(sec)   — размеры и длительности с локальными единицами и разделителями
"""
import importlib

from PySide6.QtCore import QDate, QDateTime, QLocale

LANGS = [("en", "English"), ("ru", "Русский"), ("es", "Español"), ("de", "Deutsch"),
         ("fr", "Français"), ("pt", "Português (Brasil)"), ("it", "Italiano"),
         ("zh", "简体中文"), ("ja", "日本語"), ("ko", "한국어"), ("tr", "Türkçe")]
LOCALES = {"en": "en_US", "ru": "ru_RU", "es": "es_ES", "de": "de_DE", "fr": "fr_FR",
           "pt": "pt_BR", "it": "it_IT", "zh": "zh_CN", "ja": "ja_JP", "ko": "ko_KR", "tr": "tr_TR"}

# английские формы множественного числа (в языках — свои)
EN_PL = {
    "files": ("{n} file", "{n} files"),
    "items": ("{n} item", "{n} items"),
    "disks": ("{n} disk", "{n} disks"),
    "selected": ("{n} item selected", "{n} items selected"),
    "events": ("{n} event", "{n} events"),
    "small_files": ("{n} small file", "{n} small files"),
    "more_items": ("{n} more item", "{n} more items"),
}

_S, _PL, _lang, _loc = {}, {}, "en", QLocale("en_US")


def detect():
    sysname = QLocale.system().name()[:2]
    return sysname if sysname in LOCALES else "en"


def set_language(code):
    global _S, _PL, _lang, _loc
    if code not in LOCALES:
        code = "en"
    _lang = code
    _loc = QLocale(LOCALES[code])
    if code == "en":
        _S, _PL = {}, {}
    else:
        m = importlib.import_module(f".{code}", __name__)
        _S, _PL = m.S, m.PL


def current():
    return _lang


def tr(s, **kw):
    t = _S.get(s, s)
    return t.format(**kw) if kw else t


def _plural_index(n):
    n = abs(int(n))
    if _lang == "ru":
        n10, n100 = n % 10, n % 100
        return 0 if n10 == 1 and n100 != 11 else 1 if 2 <= n10 <= 4 and not 12 <= n100 <= 14 else 2
    if _lang in ("zh", "ja", "ko", "tr"):
        return 0
    if _lang in ("fr", "pt"):
        return 0 if n in (0, 1) else 1
    return 0 if n == 1 else 1


def nt(key, n, **kw):
    forms = _PL.get(key) or EN_PL[key]
    s = forms[min(_plural_index(n), len(forms) - 1)]
    return s.format(n=fmt_int(n), **kw)


def fmt_int(n):
    return _loc.toString(int(n))


def fmt_num(x, digits=1):
    return _loc.toString(float(x), "f", digits)


def fmt_dt(ts):
    return _loc.toString(QDateTime.fromSecsSinceEpoch(int(ts)), QLocale.ShortFormat)


def fmt_date(ts):
    return _loc.toString(QDateTime.fromSecsSinceEpoch(int(ts)).date(), QLocale.ShortFormat)


_UNITS = ("{n} B", "{n} KB", "{n} MB", "{n} GB", "{n} TB", "{n} PB")


def human(n, digits=1):
    n = float(n)
    for i, u in enumerate(_UNITS):
        if abs(n) < 1024 or i == len(_UNITS) - 1:
            return tr(u, n=fmt_int(n) if i == 0 else fmt_num(n, digits))
        n /= 1024


def dur(sec):
    sec = int(max(sec, 0))
    if sec < 60:
        return tr("{n} s", n=sec)
    if sec < 3600:
        return tr("{n} min", n=sec // 60)
    if sec < 86400:
        h, m = divmod(sec // 60, 60)
        return tr("{n} h", n=h) + (" " + tr("{n} min", n=m) if m else "")
    d, h = divmod(sec // 3600, 24)
    return tr("{n} d", n=d) + (" " + tr("{n} h", n=h) if h else "")
