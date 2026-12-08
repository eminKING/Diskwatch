"""Собирает все tr()/nt() ключи из исходников (используется для проверки переводов)."""
import ast, glob, json, os, sys

def keys():
    tr, nt = set(), set()
    for f in glob.glob(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "diskwatch", "*.py")):
        for n in ast.walk(ast.parse(open(f, encoding="utf-8").read())):
            if isinstance(n, ast.Call) and isinstance(n.func, ast.Name) and n.func.id in ("tr", "nt") and n.args:
                a = n.args[0]
                if isinstance(a, ast.Constant) and isinstance(a.value, str):
                    (tr if n.func.id == "tr" else nt).add(a.value)
    return sorted(tr), sorted(nt)

if __name__ == "__main__":
    t, n = keys()
    print(len(t), "tr keys;", len(n), "plural keys:", n)
    if "--dump" in sys.argv:
        for k in t: print(repr(k))
