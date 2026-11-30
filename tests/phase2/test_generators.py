# Copyright (c) 2026 NitanCos
# NSYSU Design and Analysis of Algorithms — Term Project: Voronoi Diagram (Divide-and-Conquer)

"""規格 §13.2 對抗性輸入產生器的自我檢查：可重現、數量正確、值域合法、去重規則正確。"""

from random import Random

import pytest

from tests.phase2.fixtures import (
    FLOAT_TRIPLES,
    GRID3,
    HIGH_DEGREE_KS,
    LARGE_RANDOM_SPECS,
    SMALL_RANDOM_SPECS,
    adversarial_cases,
    columns,
    float_triples,
    grid3_subsets,
    high_degree_points,
    near_collinear_strip,
    random_case,
)


def in_range(points) -> bool:
    return all(isinstance(c, int) and 0 <= c <= 600 for p in points for c in p)


def test_grid3_subsets_are_all_382_subsets_of_size_4_to_9():
    subsets = grid3_subsets()
    assert len(subsets) == 382
    assert len({frozenset(s) for s in subsets}) == 382
    assert all(4 <= len(s) <= 9 and set(s) <= set(GRID3) for s in subsets)


@pytest.mark.parametrize("k", HIGH_DEGREE_KS)
def test_high_degree_points_are_distinct_and_m_is_2k_plus_2(k):
    points = high_degree_points(k)
    assert len(points) == len(set(points)) == 2 * k + 2 and in_range(points)


def test_high_degree_formula_is_limited_to_k_101():
    assert len(set(high_degree_points(101))) == 204
    with pytest.raises(ValueError):
        high_degree_points(102)


@pytest.mark.parametrize("width, n", [(0, 300), (1, 1200), (5, 2000)])
def test_near_collinear_strip(width, n):
    points = near_collinear_strip(Random(1), n, width)
    assert points == near_collinear_strip(Random(1), n, width)
    assert len(points) == len(set(points)) == n and in_range(points)
    assert all(0 <= y - (200 + x // 3) <= width for x, y in points)


def test_near_collinear_strip_refuses_too_many_points():
    with pytest.raises(ValueError):
        near_collinear_strip(Random(1), 700, 0)


@pytest.mark.parametrize("xs, per", [((100, 400), 601), ((100, 300, 500), 600)])
def test_columns(xs, per):
    points = columns(Random(2), xs, per)
    assert points == columns(Random(2), xs, per)
    assert len(points) == len(set(points)) == len(xs) * per and in_range(points)
    assert {x for x, _ in points} == set(xs)


@pytest.mark.parametrize("kind, n, seed", LARGE_RANDOM_SPECS)
def test_large_random_cases_are_reproducible(kind, n, seed):
    points = random_case(kind, n, seed)
    assert points == random_case(kind, n, seed)
    assert len(points) == n and in_range(points)
    if kind == "mixed":
        assert len(set(points)) < n, "混合型應含重複點"
    else:
        assert len(set(points)) == n


@pytest.mark.parametrize("n, seed", SMALL_RANDOM_SPECS)
def test_small_random_cases(n, seed):
    points = random_case("mixed", n, seed)
    assert len(points) == n and in_range(points)


def test_adversarial_cases_have_unique_names_and_expected_sizes():
    normal = adversarial_cases(slow=False)
    slow = adversarial_cases(slow=True)
    names = [name for name, _ in normal + slow]
    assert len(names) == len(set(names))
    assert all(in_range(points) for _, points in normal + slow)
    assert max(len(set(p)) for _, p in normal) <= 300, "一般執行的對抗性輸入應保持 n≤300"
    assert max(len(set(p)) for _, p in slow) >= 1800, "大型對抗性輸入應達 m≈2000 的規模"


def test_float_triples_are_reproducible_and_non_collinear():
    triples = float_triples(FLOAT_TRIPLES)
    assert triples == float_triples(FLOAT_TRIPLES) and len(triples) == FLOAT_TRIPLES
    for a, b, c in triples:
        assert (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0]) != 0
        assert in_range((a, b, c))
