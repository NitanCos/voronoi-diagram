# Copyright (c) 2026 NitanCos
# NSYSU Design and Analysis of Algorithms — Term Project: Voronoi Diagram (Divide-and-Conquer)

"""防止 Phase 2 測試被靜默 skip，並守住探針契約（學生決定，2026-10-19）。本檔不 skip。

- dcel／探針存在時，匯入必須成功，介面齊全（importorskip 遇到 ModuleNotFoundError 會 skip，
  內部匯入錯誤會讓 dcel 測試被靜默跳過）。
- `ring(k)` 必須回傳 dcel 實際使用的 ring 類別或其薄包裝（`r.impl`），型別來自 dcel 的模組，
  不是探針自己另寫的一份。
- 故障注入只能在探針內：dcel 本體（dcel.py 與 _dcel_*.py，探針除外）不得提到 mutation 名稱或匯入探針。
- Phase 2 測試只經由探針接觸 dcel 內部：不得直接 import dcel 的私有名稱或其他 _dcel_* 模組。
"""

import ast
import importlib
import importlib.util
import inspect
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
ENGINES = ROOT / "voronoi" / "engines"
HERE = Path(__file__).resolve().parent
PROBE = "voronoi.engines._dcel_probe"
MUTATION_NAMES = ("omit_vertex_twins", "shadow_keeps_a02", "self_loop_as_empty", "advance_edge_entry_cursor")


def _present(name: str) -> bool:
    try:
        return importlib.util.find_spec(name) is not None
    except ModuleNotFoundError:
        return False


def _dcel_modules() -> set[str]:
    names = {"voronoi.engines.dcel"} if (ENGINES / "dcel.py").exists() else set()
    names |= {f"voronoi.engines.{p.stem}" for p in ENGINES.glob("_dcel_*.py") if p.stem != "_dcel_probe"}
    return names


def test_dcel_imports_and_matches_the_api_when_present():
    if not _present("voronoi.engines.dcel"):
        return  # 2B：dcel 尚未建立；dcel 測試依設計 skip。
    module = importlib.import_module("voronoi.engines.dcel")
    for name in ("iter_construct", "construct"):
        function = getattr(module, name)
        params = inspect.signature(function).parameters
        for keyword, default in (("validate", False), ("stats", None)):
            assert keyword in params, f"{name} 缺少 keyword-only 參數 {keyword}（規格 §12.1）"
            assert params[keyword].kind is inspect.Parameter.KEYWORD_ONLY
            assert params[keyword].default is default


def test_probe_imports_and_exposes_the_frozen_interface_when_present():
    if not _present(PROBE):
        return  # 2C 撰寫探針之前，白箱測試依設計 skip。
    probe = importlib.import_module(PROBE)
    for name in ("ring", "strip_entry_gap", "MUTATIONS", "construct_mutated"):
        assert hasattr(probe, name), f"探針缺少 {name}"
    assert set(MUTATION_NAMES) <= set(probe.MUTATIONS)
    r = probe.ring(2)
    impl = getattr(r, "impl", r)
    objects = list(impl) if isinstance(impl, (list, tuple)) else [impl]
    allowed = _dcel_modules()
    assert objects and all(type(o).__module__ in allowed for o in objects), (
        f"ring(k) 必須回傳 dcel 實際使用的 ring 類別或其薄包裝（r.impl）；"
        f"實際型別 {[type(o).__module__ + '.' + type(o).__qualname__ for o in objects]}，允許的模組 {sorted(allowed)}"
    )


def test_dcel_sources_have_no_mutation_switches():
    for path in [ENGINES / "dcel.py", *ENGINES.glob("_dcel_*.py")]:
        if not path.exists() or path.stem == "_dcel_probe":
            continue
        text = path.read_text(encoding="utf-8")
        for name in (*MUTATION_NAMES, "_dcel_probe"):
            assert name not in text, f"{path.name} 提到 {name}：故障注入只能在探針內以 monkeypatch 或包裝實作"


def test_phase2_tests_touch_dcel_internals_only_through_the_probe():
    for path in HERE.glob("*.py"):
        if path.name == Path(__file__).name:
            continue
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if isinstance(node, ast.ImportFrom) and node.module:
                assert not node.module.startswith("voronoi.engines.dcel"), f"{path.name} 直接 import dcel 內部"
                assert not node.module.startswith("voronoi.engines._dcel"), f"{path.name} 直接 import _dcel 模組"
                if node.module == "voronoi.engines":
                    assert all(not a.name.startswith(("dcel", "_dcel")) for a in node.names), path.name
            if isinstance(node, ast.Import):
                for alias in node.names:
                    assert not alias.name.startswith(("voronoi.engines.dcel", "voronoi.engines._dcel")), path.name
            if isinstance(node, ast.Constant) and isinstance(node.value, str) and node.value.startswith("voronoi.engines._dcel"):
                assert node.value == PROBE, f"{path.name} 只能以字串載入探針，不得載入 {node.value}"
