# Copyright (c) 2026 NitanCos
# NSYSU Design and Analysis of Algorithms — Term Project: Voronoi Diagram (Divide-and-Conquer)

"""僅驗證 Phase 0 資料契約，不代表演算法／generator 已實作。"""

from dataclasses import FrozenInstanceError, fields, replace
from math import hypot, inf

import pytest

from voronoi.model import (
    AfterMerge,
    BeforeMerge,
    Edge,
    InputDomainError,
    SplitPosition,
    VoronoiDiagram,
    VoronoiResult,
)


@pytest.mark.parametrize("bounds", [(-inf, inf), (0.0, inf), (-inf, 0.0), (-2.0, 2.0)])
def test_edge_preserves_unbounded_or_finite_parameters(bounds):
    edge = Edge(0, 1, (300.0, 200.0), (0.0, 1.0), *bounds)
    assert (edge.t0, edge.t1) == bounds
    assert (edge.site_a, edge.site_b) == (0, 1)
    assert edge.m == (300.0, 200.0)
    assert edge.u == (0.0, 1.0)


def test_events_hold_immutable_snapshots_and_global_site_ids():
    # 手工建立型別樣本；不呼叫或模擬建構演算法。
    points = ((200.0, 200.0), (400.0, 200.0))
    left = VoronoiDiagram(points, (0,), (), (0,))
    right = VoronoiDiagram(points, (1,), (), (1,))
    before = BeforeMerge(0, left, right, SplitPosition(0, 1))
    edge = Edge(0, 1, (300.0, 200.0), (0.0, 1.0))
    merged = VoronoiDiagram(points, (0, 1), (edge,), (0, 1))
    after = AfterMerge(0, (edge,), merged)
    assert before.left.site_ids == (0,)
    assert before.right.site_ids == (1,)
    assert before.split == SplitPosition(0, 1)
    assert after.diagram.points is before.left.points
    assert after.diagram.edges[0].site_a == before.left.site_ids[0]
    assert after.diagram.edges[0].site_b == before.right.site_ids[0]
    shortened = replace(edge, t0=0.0)
    assert shortened.t0 == 0.0
    assert edge.t0 == -inf  # 後續 engine 應以替換值的方式更新，不能污染事件。
    assert before.left.edges == ()
    with pytest.raises(FrozenInstanceError):
        edge.t0 = 0.0
    with pytest.raises(FrozenInstanceError):
        after.depth = 1
    with pytest.raises(TypeError):
        merged.edges[0] = shortened


def test_split_supports_equal_x_and_result_retains_duplicate_inputs():
    points = ((200.0, 100.0), (200.0, 400.0))
    diagram = VoronoiDiagram(points, (0, 1), (), (0, 1))
    split = SplitPosition(0, 1)
    result = VoronoiResult((points[1], points[0], points[1]), diagram)
    assert diagram.points[split.left_site] < diagram.points[split.right_site]
    assert len(result.input_points) == 3
    assert len(result.diagram.points) == 2


def test_public_snapshot_excludes_engine_incident_index():
    points = ((100.0, 100.0), (200.0, 200.0), (300.0, 300.0))
    leaf = VoronoiDiagram(points, (1,), (), (1,))
    assert {field.name for field in fields(leaf)} == {"points", "site_ids", "edges", "hull"}
    assert not hasattr(leaf, "incident_edges")
    assert leaf.points is points  # 全域表共享，子問題只保存自己的集合。
    assert leaf.site_ids == leaf.hull == (1,)


@pytest.mark.parametrize(
    ("px", "py", "midpoint", "direction"),
    [
        ((100.0, 200.0), (500.0, 200.0), (300.0, 200.0), (0.0, 1.0)),
        ((200.0, 100.0), (200.0, 500.0), (200.0, 300.0), (-1.0, 0.0)),
        ((100.0, 500.0), (400.0, 100.0), (250.0, 300.0), (0.8, 0.6)),
    ],
)
def test_canonical_hp_edge_direction_matches_forward_direction(px, py, midpoint, direction):
    # 手工 HP 片段，僅驗證契約；不提前實作平分線 helper 或 HP 演算法。
    # site 1、2 分別位於 lexical 左右子集，並非只依 x 判斷。
    points = ((0.0, 0.0), px, py, (600.0, 600.0))
    edge = Edge(1, 2, midpoint, direction, -10.0, 20.0)
    hp = AfterMerge(0, (edge,), VoronoiDiagram(points, (1, 2), (edge,), (1, 2)))
    assert edge.site_a < edge.site_b
    assert points[edge.site_a] < points[edge.site_b]
    assert edge.m == tuple((a + b) / 2 for a, b in zip(px, py))
    dx, dy = py[0] - px[0], py[1] - px[1]
    length = hypot(dx, dy)
    forward = (-dy / length, dx / length)
    assert hp.hp[0].u == pytest.approx(forward)
    assert hypot(*edge.u) == pytest.approx(1.0)
    assert dx * edge.u[1] - dy * edge.u[0] > 0
    # t 增加時，片段沿 HP 的前進方向走，不是相反方向。
    displacement = tuple((edge.t1 - edge.t0) * value for value in edge.u)
    assert sum(a * b for a, b in zip(displacement, forward)) > 0


def test_input_domain_error_is_value_error_distinct_from_io_format_error():
    # 只驗證 A-03 第 1 款整合補充的型別契約；值域驗證屬 engine 入口，尚未實作。
    from voronoi.io_formats import FormatError

    assert issubclass(InputDomainError, ValueError)
    assert not issubclass(InputDomainError, FormatError)
    assert not issubclass(FormatError, InputDomainError)
    assert InputDomainError.__module__ == "voronoi.model"
