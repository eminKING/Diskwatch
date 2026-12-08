
import ast
from pathlib import Path

path = Path("diskwatch/theme.py")
tree = ast.parse(path.read_text(encoding="utf-8"))

for node in tree.body:
    if isinstance(node, ast.Assign):
        if any(
            isinstance(t, ast.Name) and t.id == "APP_ICON_SVG"
            for t in node.targets
        ):
            svg = ast.literal_eval(node.value)
            break
else:
    raise RuntimeError("APP_ICON_SVG не найден")

Path("diskwatch.svg").write_text(svg, encoding="utf-8")
print("Иконка сохранена: diskwatch.svg")
