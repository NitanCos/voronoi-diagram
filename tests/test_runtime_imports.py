# Copyright (c) 2026 NitanCos
# NSYSU Design and Analysis of Algorithms — Term Project: Voronoi Diagram (Divide-and-Conquer)

"""執行期只用標準函式庫（穩定設計；P2-D7）：voronoi/、gui/、main.py 不得 import matplotlib、numpy、scipy 或 bench。

matplotlib 只是 bench/ 的 dev dependency；numpy／scipy 只供測試。以 AST 檢查所有 import（含函式內的延遲 import）。
"""

import ast
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FORBIDDEN = ("matplotlib", "numpy", "scipy", "bench", "pytest")


def runtime_sources() -> list[Path]:
    return sorted((ROOT / "voronoi").rglob("*.py")) + sorted((ROOT / "gui").rglob("*.py")) + [ROOT / "main.py"]


def imported_modules(path: Path) -> set[str]:
    names = set()
    for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
        if isinstance(node, ast.Import):
            names |= {alias.name for alias in node.names}
        elif isinstance(node, ast.ImportFrom) and node.module and node.level == 0:
            names.add(node.module)
    return names


def test_runtime_does_not_import_dev_dependencies():
    sources = runtime_sources()
    assert len(sources) > 10
    offenders = [
        f"{path.relative_to(ROOT)}：{name}"
        for path in sources
        for name in imported_modules(path)
        if name.split(".")[0] in FORBIDDEN
    ]
    assert not offenders, "執行期 import 了 dev／測試依賴：" + "、".join(offenders)


def test_bench_is_the_only_matplotlib_user():
    users = [path for path in ROOT.rglob("*.py")
             if "envs" not in path.parts and any(n.split(".")[0] == "matplotlib" for n in imported_modules(path))]
    assert all(path.parts[len(ROOT.parts)] == "bench" for path in users), users
