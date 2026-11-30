# Copyright (c) 2026 NitanCos
# NSYSU Design and Analysis of Algorithms — Term Project: Voronoi Diagram (Divide-and-Conquer)

"""差分測試工具：比對兩個 engine 的整個事件序列（規格 v1.2 §0.4，逐項 Python `==`）。

不放寬成集合相等或容差比較。不一致時回報第一個不同的事件編號（0 起算）、事件種類、
merge 深度與子問題範圍，以及差異摘要（HP 第幾段、缺少／多出的 site pair、第一條不同
Edge 的欄位、hull 等）。本模組不 import 任何 engine；engine 模組由呼叫端傳入。
"""

from collections.abc import Sequence
from dataclasses import dataclass, fields

from tests.support.report import format_points
from voronoi.model import AfterMerge, BeforeMerge, Edge, VoronoiDiagram, VoronoiResult

DETAIL_LIMIT = 12


@dataclass
class Trace:
    events: list
    result: VoronoiResult | None
    error: BaseException | None


def trace(engine, points: Sequence, **kwargs) -> Trace:
    """耗盡 engine.iter_construct(points, **kwargs)；捕捉例外而不中斷比較。"""
    events: list = []
    try:
        generator = engine.iter_construct(list(points), **kwargs)
        while True:
            events.append(next(generator))
    except StopIteration as stop:
        return Trace(events, stop.value, None)
    except Exception as error:  # noqa: BLE001 - 比較兩邊的例外狀態，訊息中附原始型別
        return Trace(events, None, error)


def _kind(event) -> str:
    return type(event).__name__


def _range(event) -> str:
    if isinstance(event, BeforeMerge):
        ids = event.left.site_ids + event.right.site_ids
    elif isinstance(event, AfterMerge):
        ids = event.diagram.site_ids
    else:
        return "?"
    return f"[{ids[0]}, {ids[-1] + 1})" if ids else "[]"


def _where(index: int, event) -> str:
    depth = getattr(event, "depth", "?")
    return f"第 {index} 個事件（0 起算）{_kind(event)}，merge 深度 {depth}，子問題 {_range(event)}"


def edge_differences(expected: Edge, actual: Edge) -> list[str]:
    return [
        f"{f.name}: 預期 {getattr(expected, f.name)!r}，實際 {getattr(actual, f.name)!r}"
        for f in fields(Edge)
        if getattr(expected, f.name) != getattr(actual, f.name)
    ]


def diagram_differences(expected: VoronoiDiagram, actual: VoronoiDiagram, label: str) -> list[str]:
    details: list[str] = []
    if expected.points != actual.points:
        details.append(f"{label}.points 不同")
    if expected.site_ids != actual.site_ids:
        details.append(f"{label}.site_ids：預期 {expected.site_ids}，實際 {actual.site_ids}")
    if expected.hull != actual.hull:
        details.append(f"{label}.hull：預期 {expected.hull}，實際 {actual.hull}")
    if expected.edges != actual.edges:
        exp_pairs = [(e.site_a, e.site_b) for e in expected.edges]
        act_pairs = [(e.site_a, e.site_b) for e in actual.edges]
        missing = sorted(set(exp_pairs) - set(act_pairs))
        extra = sorted(set(act_pairs) - set(exp_pairs))
        if missing:
            details.append(f"{label}.edges 缺少 pair {missing}")
        if extra:
            details.append(f"{label}.edges 多出 pair {extra}")
        if len(expected.edges) != len(actual.edges):
            details.append(f"{label}.edges 數量：預期 {len(expected.edges)}，實際 {len(actual.edges)}")
        for i, (e, a) in enumerate(zip(expected.edges, actual.edges)):
            if e != a:
                details.append(f"{label}.edges[{i}] 第一條不同的 Edge（預期 pair {(e.site_a, e.site_b)}）："
                               + "；".join(edge_differences(e, a) or ["型別或身份不同"]))
                break
    return details


def event_differences(expected, actual) -> list[str]:
    if type(expected) is not type(actual):
        return [f"事件種類：預期 {_kind(expected)}，實際 {_kind(actual)}"]
    details: list[str] = []
    if expected.depth != actual.depth:
        details.append(f"depth：預期 {expected.depth}，實際 {actual.depth}")
    if isinstance(expected, BeforeMerge):
        if expected.split != actual.split:
            details.append(f"split：預期 {expected.split}，實際 {actual.split}")
        details += diagram_differences(expected.left, actual.left, "left")
        details += diagram_differences(expected.right, actual.right, "right")
    elif isinstance(expected, AfterMerge):
        if len(expected.hp) != len(actual.hp):
            details.append(f"hp 段數：預期 {len(expected.hp)}，實際 {len(actual.hp)}")
        for i, (e, a) in enumerate(zip(expected.hp, actual.hp)):
            if e != a:
                details.append(f"hp[{i}] 第一段不同（預期 pair {(e.site_a, e.site_b)}）："
                               + "；".join(edge_differences(e, a) or ["型別或身份不同"]))
                break
        details += diagram_differences(expected.diagram, actual.diagram, "diagram")
    if not details:
        details.append("欄位逐一相等但事件物件 != （型別或身份不同）")
    return details


def first_difference(expected: Trace, actual: Trace) -> str | None:
    """回傳第一個差異的描述；完全相同時回傳 None。"""
    for index in range(max(len(expected.events), len(actual.events))):
        if index >= len(actual.events):
            event = expected.events[index]
            cause = f"；實際 engine 在此之前拋出 {type(actual.error).__name__}: {actual.error}" if actual.error else ""
            return f"{_where(index, event)}：實際 engine 沒有產生這個事件{cause}"
        if index >= len(expected.events):
            event = actual.events[index]
            cause = f"；預期 engine 在此之前拋出 {type(expected.error).__name__}: {expected.error}" if expected.error else ""
            return f"{_where(index, event)}：實際 engine 多產生了這個事件{cause}"
        e, a = expected.events[index], actual.events[index]
        if e != a:
            details = event_differences(e, a)[:DETAIL_LIMIT]
            return f"{_where(index, e)} 不同：\n  - " + "\n  - ".join(details)
    if (expected.error is None) != (actual.error is None):
        who, err = ("實際", actual.error) if actual.error else ("預期", expected.error)
        return f"全部 {len(expected.events)} 個事件相同之後，{who} engine 拋出 {type(err).__name__}: {err}"
    if expected.error is not None:
        if type(expected.error) is not type(actual.error) or str(expected.error) != str(actual.error):
            return f"兩邊都拋出例外但不同：預期 {expected.error!r}，實際 {actual.error!r}"
        return None
    if expected.result != actual.result:
        details: list[str] = []
        if expected.result.input_points != actual.result.input_points:
            details.append("input_points 不同")
        details += diagram_differences(expected.result.diagram, actual.result.diagram, "result.diagram")
        return f"全部 {len(expected.events)} 個事件相同，最終 VoronoiResult 不同：\n  - " + "\n  - ".join(
            details[:DETAIL_LIMIT] or ["欄位逐一相等但物件 !="]
        )
    return None


def assert_same_trace(points: Sequence, expected_engine, actual_engine, *, label: str = "", **actual_kwargs) -> Trace:
    """以 expected_engine（baseline）為參照，比對 actual_engine 的整個事件序列；回傳 actual 的 Trace。"""
    expected = trace(expected_engine, points)
    if expected.error is not None:
        raise AssertionError(f"參照 engine 本身拋出例外：{expected.error!r}；點集 {format_points(points)}")
    actual = trace(actual_engine, points, **actual_kwargs)
    difference = first_difference(expected, actual)
    if difference is not None:
        options = f"（參數 {actual_kwargs}）" if actual_kwargs else ""
        raise AssertionError(
            f"差分測試失敗{f'［{label}］' if label else ''}{options}：{difference}\n"
            f"重現點集（原始輸入順序）：{format_points(points)}"
        )
    return actual
