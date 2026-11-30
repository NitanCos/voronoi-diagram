# Copyright (c) 2026 NitanCos
# NSYSU Design and Analysis of Algorithms — Term Project: Voronoi Diagram (Divide-and-Conquer)

"""手工資料測輸出，不呼叫 hull／HP／建構演算法或 scipy。"""

from math import inf
from pathlib import Path
from random import Random

import pytest

from voronoi.clip import drawing_segments, output_segments
from voronoi.io_formats import build_output, serialize_output
from voronoi.model import Edge, VoronoiDiagram

OFFICIAL = Path(__file__).resolve().parents[1] / "data" / "official"


def test_handwritten_grid_ridge_intervals_merge_to_sample_b():
    # 已知規則格點的手工 cell 區間，不是 VD 建構演算法：
    # 每個內部邊長 50、外圈為射線，兩方向各 110 條。
    points = tuple((float(x), float(y)) for x in range(50, 551, 50) for y in range(50, 551, 50))
    edges = []
    for xi in range(10):
        for yi in range(11):
            lo, hi = (-inf if yi == 0 else -25), (inf if yi == 10 else 25)
            edges.append(Edge(xi * 11 + yi, (xi + 1) * 11 + yi, (75 + 50 * xi, 50 + 50 * yi), (0, 1), lo, hi))
    for xi in range(11):
        for yi in range(10):
            lo, hi = (-inf if xi == 10 else -25), (inf if xi == 0 else 25)
            edges.append(Edge(xi * 11 + yi, xi * 11 + yi + 1, (50 + 50 * xi, 75 + 50 * yi), (-1, 0), lo, hi))
    diagram = VoronoiDiagram(points, tuple(range(121)), tuple(edges), ())
    assert len(drawing_segments(edges)) == 220  # GUI 保留各個 site-pair 邊。
    output = serialize_output(build_output(diagram))
    expected = (OFFICIAL / "sample_b.txt").read_text(encoding="utf-8")
    assert [line.split() for line in output.splitlines()] == [line.split() for line in expected.splitlines()]
    rng = Random(153040064)
    rng.shuffle(edges)
    assert output_segments(edges) == build_output(diagram).segments


@pytest.mark.parametrize("value,expected", [(100 - 1e-10, 100), (100 - 1e-8, 99), (100.9, 100)])
def test_floor_uses_tiny_output_epsilon_not_geometry_epsilon(value, expected):
    edge = Edge(0, 1, (value, 300), (0, 1), -inf, inf)
    assert output_segments((edge,)) == ((expected, 0, expected, 600),)


def test_diagonal_chain_merges_before_floor_and_has_lexical_endpoints():
    # 3-4-5 方向，起點不同、參數原點不同，避免只處理水平／垂直的假合併。
    edges = (
        Edge(0, 1, (180, 240), (0.6, 0.8), -100, 100),
        Edge(1, 2, (240, 320), (0.6, 0.8), 0, 100),
        Edge(2, 3, (300, 400), (0.6, 0.8), 0, 100),
    )
    assert output_segments(edges) == ((120, 160, 360, 480),)
    assert len(drawing_segments(edges)) == 3


def test_merge_does_not_join_noncollinear_ridges_at_vertex():
    edges = (
        Edge(0, 1, (300, 300), (1, 0), -100, 0),
        Edge(1, 2, (300, 300), (0, 1), 0, 100),
    )
    assert output_segments(edges) == ((200, 300, 300, 300), (300, 300, 300, 400))
