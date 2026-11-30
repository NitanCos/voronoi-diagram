# Copyright (c) 2026 NitanCos
# NSYSU Design and Analysis of Algorithms — Term Project: Voronoi Diagram (Divide-and-Conquer)

"""裁判自我測試用的「參考事件產生器」：以精確參考解暴力產生 engine 應有的事件序列。

用途：在 baseline engine 尚未存在時，以 `pytest --reference-engine` 讓 tests/phase1b
全部對它執行，證明這些驗收測試對一個正確的 engine 不會誤判失敗。

它**不是** D&C 演算法、不是 baseline 的 stub，也不放在 voronoi/：每個子集合直接以
O(n³) 定義計算 VD，HP 由 merge 後跨左右的 edges 串接而成。它違反 D-02（沒有真正暫停
計算），因此只能作為測試替身，不得被產品程式 import。
"""

from collections.abc import Sequence
from math import isfinite

from tests.support.engine_checks import expected_merges
from tests.support.exact_vd import exact_edges, expected_hull, float_parameters
from voronoi.model import (
    AfterMerge,
    BeforeMerge,
    Edge,
    InputDomainError,
    SplitPosition,
    VoronoiDiagram,
    VoronoiResult,
)


def _validate(points: Sequence) -> tuple[tuple[int, int], ...]:
    result = []
    for index, point in enumerate(points):
        x, y = point
        for value in (x, y):
            if not (isinstance(value, (int, float)) and isfinite(value) and value == int(value)
                    and 0 <= value <= 600):
                raise InputDomainError(f"index {index} 的點 {point!r} 不在 [0,600] 整數值域")
        result.append((int(x), int(y)))
    return tuple(result)


def _diagram(public_points, ints, lo: int, hi: int) -> VoronoiDiagram:
    ids = tuple(range(lo, hi))
    edges = []
    for pair, exact in sorted(exact_edges(ints, ids).items()):
        m, u, t0, t1 = float_parameters(ints, exact)
        edges.append(Edge(pair[0], pair[1], m, u, t0, t1))
    return VoronoiDiagram(public_points, ids, tuple(edges), expected_hull(ints, ids))


def _hp_chain(diagram: VoronoiDiagram, mid: int) -> tuple[Edge, ...]:
    cross = [e for e in diagram.edges if e.site_a < mid <= e.site_b]
    # 依 HP 前進順序：首段 t0=-inf；其後每段起點等於前一段終點。
    def start_key(edge):
        return (isfinite(edge.t0),)

    remaining = sorted(cross, key=start_key)
    chain = [remaining.pop(0)]
    while remaining:
        last = chain[-1]
        end = (last.m[0] + last.t1 * last.u[0], last.m[1] + last.t1 * last.u[1])

        def gap(edge):
            start = (edge.m[0] + edge.t0 * edge.u[0], edge.m[1] + edge.t0 * edge.u[1])
            return abs(start[0] - end[0]) + abs(start[1] - end[1])

        nearest = min(remaining, key=gap)
        remaining.remove(nearest)
        chain.append(nearest)
    return tuple(chain)


def iter_construct(points: Sequence):
    ints_input = _validate(points)
    ints = tuple(sorted(set(ints_input)))
    public = tuple((float(x), float(y)) for x, y in ints)
    n = len(ints)
    cache: dict[tuple[int, int], VoronoiDiagram] = {}

    def get(lo: int, hi: int) -> VoronoiDiagram:
        if hi - lo == 1:
            return VoronoiDiagram(public, (lo,), (), (lo,))
        return cache[(lo, hi)]

    for lo, mid, hi, depth in expected_merges(n):
        yield BeforeMerge(depth, get(lo, mid), get(mid, hi), SplitPosition(mid - 1, mid))
        merged = _diagram(public, ints, lo, hi)
        cache[(lo, hi)] = merged
        yield AfterMerge(depth, _hp_chain(merged, mid), merged)
    if n == 0:
        final = VoronoiDiagram(public, (), (), ())
    elif n == 1:
        final = get(0, 1)
    else:
        final = cache[(0, n)]
    return VoronoiResult(tuple(tuple(p) for p in points), final)


def construct(points: Sequence) -> VoronoiResult:
    generator = iter_construct(points)
    while True:
        try:
            next(generator)
        except StopIteration as stop:
            return stop.value
