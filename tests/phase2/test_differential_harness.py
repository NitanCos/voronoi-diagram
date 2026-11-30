# Copyright (c) 2026 NitanCos
# NSYSU Design and Analysis of Algorithms — Term Project: Voronoi Diagram (Divide-and-Conquer)

"""差分測試工具的自我測試（現在就執行；比照 1B 的 judge mutation 測試）。

以「故意在某個事件改動一個欄位」的 baseline 包裝 engine 當作待測 engine，確認差分工具會失敗，
並指出正確的第一個事件編號、merge 深度與差異位置；baseline 對 baseline 則必須完全相同。
"""

from dataclasses import replace
from math import inf, isfinite, nextafter

import pytest

from tests.phase2.differential import assert_same_trace, first_difference, trace
from tests.phase2.fixtures import named
from tests.support.fixtures import custom_by_id
from voronoi.engines import baseline
from voronoi.model import AfterMerge, BeforeMerge, TopologyDiagnosticError

R02B = named()["cell-reentry-two-cuts"].points  # 3 次 merge，6 個事件
CIRCLE = named()["high-order-circle"].points


def nudge(edge):
    """把一個有限參數移到下一個 float；全為無限時改動 m。"""
    for name in ("t1", "t0"):
        value = getattr(edge, name)
        if isfinite(value):
            return replace(edge, **{name: nextafter(value, inf)})
    return replace(edge, m=(nextafter(edge.m[0], inf), edge.m[1]))


class Mutated:
    """baseline 包裝：在第 index 個事件套用 mutate（回傳 None 表示略過該事件），或改動最終結果。"""

    def __init__(self, index=None, mutate=None, *, result=None, extra=False, fail=False):
        self.index, self.mutate, self.result, self.extra, self.fail = index, mutate, result, extra, fail

    def iter_construct(self, points):
        generator = baseline.iter_construct(points)
        index = 0
        while True:
            try:
                event = next(generator)
            except StopIteration as stop:
                if self.extra:
                    yield event_copy
                return self.result(stop.value) if self.result else stop.value
            event_copy = event
            if index == self.index:
                if self.fail:
                    raise TopologyDiagnosticError("故意注入的診斷")
                event = self.mutate(event)
            index += 1
            if event is not None:
                yield event

    def construct(self, points):
        generator = self.iter_construct(points)
        while True:
            try:
                next(generator)
            except StopIteration as stop:
                return stop.value


def events_of(points):
    return trace(baseline, points).events


def last_index(points, kind):
    events = events_of(points)
    return max(i for i, e in enumerate(events) if isinstance(e, kind))


def difference(points, engine):
    return first_difference(trace(baseline, points), trace(engine, points))


@pytest.mark.parametrize("case_id", sorted(named()))
def test_baseline_against_itself_has_no_difference(case_id):
    points = named()[case_id].points
    assert difference(points, baseline) is None
    assert_same_trace(points, baseline, baseline)


@pytest.mark.parametrize("case_id", ["r02-b", "cocircle12", "grid25", "mixed-n30-seed153043064"])
def test_custom_fixtures_against_themselves(case_id):
    points = custom_by_id()[case_id].points
    assert difference(points, baseline) is None


def _hp_mutation(event):
    return replace(event, hp=(nudge(event.hp[0]),) + event.hp[1:])


def _diagram_mutation(event):
    edges = event.diagram.edges
    return replace(event, diagram=replace(event.diagram, edges=edges[:-1] + (nudge(edges[-1]),)))


def _drop_diagram_edge(event):
    return replace(event, diagram=replace(event.diagram, edges=event.diagram.edges[1:]))


def _before_mutation(event):
    left = event.left
    return replace(event, left=replace(left, edges=(nudge(left.edges[0]),) + left.edges[1:]))


@pytest.mark.parametrize("points", [R02B, CIRCLE], ids=["r02b", "circle12"])
def test_hp_mutation_is_reported_with_index_and_depth(points):
    index = last_index(points, AfterMerge)
    message = difference(points, Mutated(index, _hp_mutation))
    assert message is not None
    assert f"第 {index} 個事件（0 起算）AfterMerge" in message
    assert "merge 深度 0" in message and "hp[0]" in message


@pytest.mark.parametrize("points", [R02B, CIRCLE], ids=["r02b", "circle12"])
def test_diagram_edge_mutation_is_reported(points):
    events = events_of(points)
    index = next(i for i, e in enumerate(events) if isinstance(e, AfterMerge) and e.diagram.edges)
    depth = events[index].depth
    message = difference(points, Mutated(index, _diagram_mutation))
    assert f"第 {index} 個事件（0 起算）AfterMerge，merge 深度 {depth}" in message
    assert "diagram.edges[" in message and "第一條不同的 Edge" in message


def test_missing_diagram_edge_reports_pair():
    index = last_index(R02B, AfterMerge)
    message = difference(R02B, Mutated(index, _drop_diagram_edge))
    assert "diagram.edges 缺少 pair" in message


def test_before_merge_mutation_is_reported():
    events = events_of(CIRCLE)
    index = next(i for i, e in enumerate(events) if isinstance(e, BeforeMerge) and e.left.edges)
    message = difference(CIRCLE, Mutated(index, _before_mutation))
    assert f"第 {index} 個事件（0 起算）BeforeMerge" in message and "left.edges[0]" in message


def test_result_mutation_is_reported_after_identical_events():
    def mutate_result(result):
        edges = result.diagram.edges
        return replace(result, diagram=replace(result.diagram, edges=(nudge(edges[0]),) + edges[1:]))

    message = difference(R02B, Mutated(result=mutate_result))
    assert "最終 VoronoiResult 不同" in message and "result.diagram.edges[0]" in message


def test_missing_and_extra_events_are_reported():
    message = difference(R02B, Mutated(2, lambda event: None))
    assert "第 2 個事件" in message
    message = difference(R02B, Mutated(extra=True))
    assert f"第 {len(events_of(R02B))} 個事件" in message and "多產生" in message


def test_exception_in_candidate_is_reported_with_event_index():
    message = difference(R02B, Mutated(3, fail=True))
    assert "第 3 個事件" in message and "TopologyDiagnosticError" in message


def test_assert_same_trace_raises_with_reproducible_points():
    index = last_index(R02B, AfterMerge)
    with pytest.raises(AssertionError) as info:
        assert_same_trace(R02B, baseline, Mutated(index, _hp_mutation), label="自我測試")
    text = str(info.value)
    assert "差分測試失敗［自我測試］" in text and "重現點集" in text and "(100, 200)" in text
