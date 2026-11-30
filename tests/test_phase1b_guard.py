# Copyright (c) 2026 NitanCos
# NSYSU Design and Analysis of Algorithms — Term Project: Voronoi Diagram (Divide-and-Conquer)

"""防止 tests/phase1b 被誤 skip：baseline 模組存在時，匯入必須成功。

pytest.importorskip 遇到 ModuleNotFoundError 會 skip；若 baseline 已建立但其內部匯入失敗
（例如缺少 voronoi.hull），tests/phase1b 會被靜默跳過。本測試不 skip，會在該情況直接失敗。
另確認測試裁判不依賴 engine 或 engine 幾何程式碼。
"""

import ast
import importlib
import importlib.util
from pathlib import Path

SUPPORT = Path(__file__).resolve().parent / "support"


def test_baseline_imports_when_present():
    if importlib.util.find_spec("voronoi.engines.baseline") is None:
        return  # 1B-1：engine 尚未建立；tests/phase1b 依設計全部 skip。
    module = importlib.import_module("voronoi.engines.baseline")
    assert callable(module.iter_construct) and callable(module.construct)


def test_judge_does_not_import_engine_or_engine_geometry():
    forbidden = ("voronoi.engines", "voronoi.hull", "voronoi.geometry", "voronoi.clip")
    for source in SUPPORT.glob("*.py"):
        tree = ast.parse(source.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            names = []
            if isinstance(node, ast.Import):
                names = [alias.name for alias in node.names]
            elif isinstance(node, ast.ImportFrom) and node.module:
                names = [node.module]
            for name in names:
                assert not name.startswith(forbidden), f"{source.name} 匯入 {name}"
