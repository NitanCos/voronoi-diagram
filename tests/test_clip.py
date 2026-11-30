# Copyright (c) 2026 NitanCos
# NSYSU Design and Analysis of Algorithms — Term Project: Voronoi Diagram (Divide-and-Conquer)

from math import inf
from random import Random

import pytest

from voronoi.clip import LineInterval, clip_line, drawing_segments, merge_collinear, output_segments
from voronoi.geometry import EPS, distance, normalize, parameter_of, point_at
from voronoi.model import Edge


@pytest.mark.parametrize(
    "line,expected",
    [
        (LineInterval((300, 300), (0, 1), -inf, inf), ((300, 0), (300, 600))),
        (LineInterval((300, 300), (1, 0), 0, inf), ((300, 300), (600, 300))),
        (LineInterval((300, 300), (1, 0), -inf, 0), ((0, 300), (300, 300))),
        (LineInterval((0, 100), (1, 0), -100, 700), ((0, 100), (600, 100))),
        (LineInterval((20, 40), (1, 0), 10, 30), ((30, 40), (50, 40))),
        (LineInterval((0, 0), (-1, 0), 1, inf), None),
        (LineInterval((-1, 0), (0, 1), -inf, inf), None),
        (LineInterval((600, 0), (0, 1), -inf, inf), ((600, 0), (600, 600))),
        (LineInterval((0, 0), (-1, -1), 0, inf), None),  # 只碰角點。
        (LineInterval((100, 100), (1, 0), 1, 1), None),
    ],
)
def test_liang_barsky_finite_ray_and_line(line, expected):
    assert clip_line(line) == expected


def test_clipped_boundary_is_exact_despite_cancellation_residue():
    # 固定 seed 掃描發現：舊版計算 0 邊界交點卻得到 2.84e-14。
    line = LineInterval((211.02550512299933, 363.58325013124517),
                        (0.7205256193244085, 0.6934283177785412), -inf, inf)
    segment = clip_line(line)
    assert segment[0][0] == 0.0
    assert any(value in (0.0, 600.0) for value in segment[1])
    # 真正位於內部的 finite 端點即使很靠近邊界也不能被放大成邊界。
    near_boundary = LineInterval((600 - 1e-8, 300), (1, 0), -1, 0)
    assert clip_line(near_boundary)[1][0] == 600 - 1e-8


def test_near_parallel_nonzero_direction_is_not_discarded():
    direction = normalize((1e-10, 1.0))
    segment = clip_line(LineInterval((300, 300), direction, -inf, inf))
    assert segment[0] == pytest.approx((300 - 3e-8, 0))
    assert segment[1] == pytest.approx((300 + 3e-8, 600))


def test_merge_chain_with_shifted_origins_and_opposite_directions():
    edges = (
        Edge(0, 1, (100, 200), (1, 0), -inf, 0),
        Edge(1, 2, (100, 200), (1, 0), 0, 100),
        Edge(2, 3, (300, 200), (-1, 0), -inf, 100),
    )
    assert len(merge_collinear(edges)) == 1
    assert output_segments(edges) == ((0, 200, 600, 200),)
    assert len(drawing_segments(edges)) == 3  # GUI 不做輸出合併。
    assert edges[0].t1 == 0  # 不變更內部 edge。
    for permutation in (edges[::-1], (edges[1], edges[2], edges[0])):
        assert output_segments(permutation) == output_segments(edges)


def test_no_merging_by_floor_clipping_or_positive_gap():
    edges = (
        Edge(0, 1, (0, 100.1), (1, 0), 0, 100.8),
        Edge(1, 2, (0, 100.1), (1, 0), 100.9, 200.8),
        Edge(2, 3, (0, 100.3), (1, 0), 200.8, 300.8),
    )
    assert len(merge_collinear(edges)) == 3
    assert output_segments(edges) == ((0, 100, 100, 100), (100, 100, 200, 100), (200, 100, 300, 100))
    outside = (Edge(0, 1, (0, 100), (1, 0), 700, 800), Edge(1, 2, (0, 100), (1, 0), 800, 900))
    assert len(merge_collinear(outside)) == 1  # 在畫布外相接也先合併。
    assert output_segments(outside) == ()


def test_crossing_parallel_and_overlapping_segments_do_not_get_union():
    edges = (
        Edge(0, 1, (0, 100), (1, 0), 0, 200),
        Edge(1, 2, (0, 100), (1, 0), 100, 300),
        Edge(2, 3, (100, 0), (0, 1), 0, 200),
        Edge(3, 4, (0, 101), (1, 0), 200, 400),
    )
    assert len(merge_collinear(edges)) == 4


def test_floor_canonical_direction_zero_length_and_duplicate_policy():
    edge = Edge(0, 1, (600 - 1e-10, 300.9), (-1, 0), 0, 300.2)
    assert output_segments((edge, edge)) == ((299, 300, 600, 300),)
    short = Edge(1, 2, (100.1, 200.1), (1, 0), 0, 0.5)
    assert clip_line(short) is not None
    assert output_segments((short,)) == ()
    vertical = Edge(0, 1, (100.3, 400.7), (0, -1), 0, 200.2)
    assert output_segments((vertical,)) == ((100, 200, 100, 400),)


def test_duplicate_infinite_line_avoids_nan():
    edge = Edge(0, 1, (100, 100), (0, 1), -inf, inf)
    assert output_segments((edge, edge)) == ((100, 0, 100, 600),)


def test_seeded_clipping_containment_membership_and_idempotence():
    rng = Random(20261015)
    for _ in range(300):
        m = (rng.uniform(-600, 1200), rng.uniform(-600, 1200))
        u = normalize((rng.uniform(1, 10), rng.uniform(-10, 10)))
        t0, t1 = sorted((rng.uniform(-1000, 0), rng.uniform(0, 1000)))
        segment = clip_line(LineInterval(m, u, t0, t1))
        # 完整性抽查：原區間中的畫布內樣本不可被裁切結果遺漏。
        for i in range(11):
            t = t0 + (t1 - t0) * i / 10
            q = point_at(m, u, t)
            if all(0 <= value <= 600 for value in q):
                assert segment is not None
                start, end = (parameter_of(p, m, u) for p in segment)
                assert start - EPS <= t <= end + EPS
        if segment is None:
            continue
        a, b = segment
        for q in segment:
            assert all(0 <= value <= 600 for value in q)
            t = parameter_of(q, m, u)
            assert t0 - EPS <= t <= t1 + EPS
            assert distance(point_at(m, u, t), q) < EPS
        # 以截後端點重建線區間，再截應保留同一幾何，不只檢查不 crash。
        length = distance(a, b)
        again = clip_line(LineInterval(a, normalize((b[0] - a[0], b[1] - a[1])), 0, length))
        assert again[0] == pytest.approx(a, abs=EPS)
        assert again[1] == pytest.approx(b, abs=EPS)
