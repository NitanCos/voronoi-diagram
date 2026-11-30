# Copyright (c) 2026 NitanCos
# NSYSU Design and Analysis of Algorithms — Term Project: Voronoi Diagram (Divide-and-Conquer)

from math import hypot, inf
from random import Random

import pytest

from voronoi.geometry import (
    EPS, add, bisector, cross, distance, dot, in_interval, line_intersection,
    normalize, parameter_of, point_at, scale, sub,
)


def test_vectors_and_screen_orientation():
    assert add((1, 2), (3, 4)) == (4, 6)
    assert sub((1, 2), (3, 4)) == (-2, -2)
    assert scale((1, 2), 3) == (3, 6)
    assert dot((1, 2), (3, 4)) == 11
    assert cross((1, 0), (0, 1)) == 1  # y 向下時是螢幕順時針。
    assert distance((0, 0), (3, 4)) == 5
    assert normalize((3, 4)) == (0.6, 0.8)


@pytest.mark.parametrize("direction", [(0, 0), (inf, 1), (float('nan'), 0)])
def test_invalid_unit_direction(direction):
    with pytest.raises(ValueError):
        normalize(direction)


@pytest.mark.parametrize("points", [((100, 100), (500, 100)), ((200, 100), (200, 500)), ((100, 500), (400, 100))])
def test_f2_bisector_contract(points):
    edge = bisector(points, 1, 0, -3, 4)
    assert (edge.site_a, edge.site_b, edge.t0, edge.t1) == (0, 1, -3, 4)
    assert hypot(*edge.u) == pytest.approx(1)
    assert cross(sub(points[1], points[0]), edge.u) > 0
    assert dot(sub(points[1], points[0]), edge.u) == pytest.approx(0)
    for t in (-500, -3, 0, 4, 800):
        q = point_at(edge.m, edge.u, t)
        assert distance(q, points[0]) == pytest.approx(distance(q, points[1]))
        assert parameter_of(q, edge.m, edge.u) == pytest.approx(t)


@pytest.mark.parametrize("a,b,t0,t1", [(0, 0, -inf, inf), (-1, 1, 0, 1), (0, 2, 0, 1), (0, 1, 3, 2), (0, 1, inf, inf)])
def test_bisector_rejects_invalid_sites_or_interval(a, b, t0, t1):
    with pytest.raises(ValueError):
        bisector(((0, 0), (1, 1)), a, b, t0, t1)


def test_duplicate_and_unsorted_sites_rejected():
    for points in (((0, 0), (0, 0)), ((1, 1), (0, 0))):
        with pytest.raises(ValueError):
            bisector(points, 0, 1)


def test_line_parameters_and_interval_tolerance():
    assert line_intersection((0, 0), (2, 0), (3, 4), (0, -2)) == (1.5, 2.0)
    assert line_intersection((0, 0), (1, 0), (0, 1), (3, 0)) is None
    assert line_intersection((0, 0), (1, 0), (0, 0), (-2, 0)) is None
    assert line_intersection((0, 0), (1, 0), (0, 1), (1, EPS / 2)) is None
    assert in_interval(-EPS / 2, 0, 1)
    assert not in_interval(-2 * EPS, 0, 1)
    assert in_interval(100, -inf, inf)
    with pytest.raises(ValueError):
        point_at((0, 0), (0, 1), inf)
    with pytest.raises(ValueError):
        line_intersection((0, 0), (0, 0), (0, 0), (1, 0))
    with pytest.raises(ValueError):
        parameter_of((1, 1), (0, 0), (0, 0))


def test_seeded_bisector_equidistance_and_intersection_symmetry():
    rng = Random(153040064)
    for _ in range(300):
        points = tuple(sorted(rng.sample([(rng.randrange(601), rng.randrange(601)) for _ in range(4)], 2)))
        if points[0] == points[1]:
            continue
        edge = bisector(points, 0, 1)
        q = point_at(edge.m, edge.u, rng.uniform(-1000, 1000))
        assert abs(distance(q, points[0]) - distance(q, points[1])) < EPS
        other_m = (rng.uniform(-600, 1200), rng.uniform(-600, 1200))
        other_u = normalize((rng.uniform(1, 10), rng.uniform(-10, 10)))
        intersection = line_intersection(edge.m, edge.u, other_m, other_u)
        reverse = line_intersection(other_m, other_u, edge.m, edge.u)
        if intersection is not None:
            t, s = intersection
            assert reverse == pytest.approx((s, t))
            assert point_at(edge.m, edge.u, t) == pytest.approx(point_at(other_m, other_u, s), abs=EPS)
