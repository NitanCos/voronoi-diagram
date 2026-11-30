# Copyright (c) 2026 NitanCos
# NSYSU Design and Analysis of Algorithms — Term Project: Voronoi Diagram (Divide-and-Conquer)

"""精確參考解：依 Voronoi edge 的定義直接以 Fraction 暴力計算（主要裁判）。

對每一對 site (a, b)，取其平分線 p(s) = m + s·w，其中 m=(a+b)/2、
w=J(b−a)=(−(b_y−a_y), b_x−a_x)，與公開 Edge 的 F2 方向一致（u = w/|w|，t = s·|w|）。
再以其他每個 site k 的半平面 {p : |p−a|² ≤ |p−k|²} 精確裁切：

    Δ_k(s) = |p(s)−k|² − |p(s)−a|² = A_k − B_k·s
    A_k = (k−a)·(k−b)，B_k = 2·cross(b−a, k−a)

保留 Δ_k ≥ 0 的閉包，所有限制取交集即得該 edge 的精確區間；空集合或單點不是 edge。
複雜度 O(n³)，只用於 n 約 30 以下（另含 sample_b 的 121 點格狀圖）。

本模組是暴力法定義的直接實作，不是任何 Voronoi 建構演算法；
不 import engine、hull 或 voronoi.geometry，不與 engine 共用幾何程式碼。
"""

from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from fractions import Fraction
from functools import cmp_to_key
from math import hypot, inf, isfinite

type IntPoint = tuple[int, int]
type ExactPoint = tuple[Fraction, Fraction]

CANVAS = 600


@dataclass(frozen=True, slots=True)
class ExactEdge:
    """site pair (a<b，全域 index) 的精確區間；lo/hi 為 None 表示 −∞／+∞。"""

    a: int
    b: int
    lo: Fraction | None
    hi: Fraction | None


def as_int_points(points: Iterable[Sequence[float]]) -> tuple[IntPoint, ...]:
    """把整數值座標轉成 int；非整數直接拋錯（裁判只處理本題的整數域）。"""
    result = []
    for index, point in enumerate(points):
        x, y = point
        if not (isfinite(x) and isfinite(y) and x == int(x) and y == int(y)):
            raise ValueError(f"裁判只接受整數座標：index {index} = {point!r}")
        result.append((int(x), int(y)))
    return tuple(result)


def sorted_unique(points: Iterable[Sequence[float]]) -> tuple[IntPoint, ...]:
    """去重並 lexical 排序；對應原規格 4.1 的全域 site 表。"""
    return tuple(sorted(set(as_int_points(points))))


def _sub(p, q):
    return (p[0] - q[0], p[1] - q[1])


def _dot(p, q):
    return p[0] * q[0] + p[1] * q[1]


def _cross(p, q):
    return p[0] * q[1] - p[1] * q[0]


def coefficients(a: IntPoint, b: IntPoint, k: IntPoint) -> tuple[int, int]:
    """回傳 (A_k, B_k)，保持原符號；Δ_k(s) = A_k − B_k·s。"""
    return _dot(_sub(k, a), _sub(k, b)), 2 * _cross(_sub(b, a), _sub(k, a))


def exact_edges(
    points: Sequence[IntPoint], site_ids: Iterable[int] | None = None
) -> dict[tuple[int, int], ExactEdge]:
    """回傳 {(a, b): ExactEdge}；a<b 為 points 的全域 index，只考慮 site_ids 子集合。"""
    ids = sorted(range(len(points)) if site_ids is None else site_ids)
    if len({points[i] for i in ids}) != len(ids):
        raise ValueError("精確參考解要求 site 已去重")
    edges: dict[tuple[int, int], ExactEdge] = {}
    for i, a in enumerate(ids):
        pa = points[a]
        for b in ids[i + 1:]:
            pb = points[b]
            mx2, my2 = pa[0] + pb[0], pa[1] + pb[1]
            # 先處理離中點近的 site，空區間可較早結束；順序不影響結果。
            others = sorted(
                (k for k in ids if k != a and k != b),
                key=lambda k: (2 * points[k][0] - mx2) ** 2 + (2 * points[k][1] - my2) ** 2,
            )
            lo: Fraction | None = None
            hi: Fraction | None = None
            empty = False
            for k in others:
                big_a, big_b = coefficients(pa, pb, points[k])
                if big_b == 0:
                    # k 與 a、b 共線：k 在 a、b 之間時整條平分線都更靠近 k。
                    if big_a < 0:
                        empty = True
                        break
                    continue
                bound = Fraction(big_a, big_b)
                if big_b > 0:
                    hi = bound if hi is None or bound < hi else hi
                else:
                    lo = bound if lo is None or bound > lo else lo
                if lo is not None and hi is not None and lo >= hi:
                    empty = True
                    break
            if not empty:
                edges[(a, b)] = ExactEdge(a, b, lo, hi)
    return edges


def midpoint(pa: IntPoint, pb: IntPoint) -> ExactPoint:
    return (Fraction(pa[0] + pb[0], 2), Fraction(pa[1] + pb[1], 2))


def direction(pa: IntPoint, pb: IntPoint) -> IntPoint:
    """未正規化的 F2 方向 w = J(b−a)。"""
    return (-(pb[1] - pa[1]), pb[0] - pa[0])


def point_on(points: Sequence[IntPoint], a: int, b: int, s: Fraction) -> ExactPoint:
    m = midpoint(points[a], points[b])
    w = direction(points[a], points[b])
    return (m[0] + s * w[0], m[1] + s * w[1])


def endpoints(points: Sequence[IntPoint], edge: ExactEdge) -> tuple[ExactPoint | None, ExactPoint | None]:
    """沿 F2 方向的起點、終點；無界端為 None。"""
    start = None if edge.lo is None else point_on(points, edge.a, edge.b, edge.lo)
    end = None if edge.hi is None else point_on(points, edge.a, edge.b, edge.hi)
    return start, end


def exact_vertices(points: Sequence[IntPoint], edges: Iterable[ExactEdge]) -> set[ExactPoint]:
    result = set()
    for edge in edges:
        for p in endpoints(points, edge):
            if p is not None:
                result.add(p)
    return result


def float_parameters(points: Sequence[IntPoint], edge: ExactEdge) -> tuple[tuple[float, float], tuple[float, float], float, float]:
    """轉成公開 Edge 的 (m, u, t0, t1) float 表示（A-03 第 6 款：t = s·|w|）。"""
    pa, pb = points[edge.a], points[edge.b]
    w = direction(pa, pb)
    length = hypot(*w)
    m = ((pa[0] + pb[0]) / 2, (pa[1] + pb[1]) / 2)
    u = (w[0] / length, w[1] / length)
    t0 = -inf if edge.lo is None else float(edge.lo) * length
    t1 = inf if edge.hi is None else float(edge.hi) * length
    return m, u, t0, t1


def circumcenter_parts(pa: IntPoint, pb: IntPoint, pc: IntPoint) -> tuple[int, int, int] | None:
    """外心的整數分子／分母 (Nx, Ny, D)，外心 = (Nx/D, Ny/D)；共線回傳 None。"""
    d = _sub(pb, pa)
    e = _sub(pc, pa)
    den = 2 * _cross(d, e)
    if den == 0:
        return None
    bb = _dot(pb, pb) - _dot(pa, pa)
    cc = _dot(pc, pc) - _dot(pa, pa)
    return bb * e[1] - d[1] * cc, d[0] * cc - bb * e[0], den


def circumcenter(pa: IntPoint, pb: IntPoint, pc: IntPoint) -> ExactPoint | None:
    """三個整數 site 的精確外心；共線回傳 None。"""
    parts = circumcenter_parts(pa, pb, pc)
    if parts is None:
        return None
    nx, ny, den = parts
    return (Fraction(nx, den), Fraction(ny, den))


def squared_distance(p: ExactPoint, q: IntPoint) -> Fraction:
    return (p[0] - q[0]) ** 2 + (p[1] - q[1]) ** 2


def angular_order(center: ExactPoint, sites: Sequence[int], points: Sequence[IntPoint]) -> list[int]:
    """依 site 相對 center 的極角精確排序（任一固定的循環順序即可）。"""

    def half(v):
        return 0 if (v[1] > 0 or (v[1] == 0 and v[0] > 0)) else 1

    def compare(i, j):
        vi = (points[i][0] - center[0], points[i][1] - center[1])
        vj = (points[j][0] - center[0], points[j][1] - center[1])
        hi_, hj = half(vi), half(vj)
        if hi_ != hj:
            return hi_ - hj
        c = vi[0] * vj[1] - vi[1] * vj[0]
        return -1 if c > 0 else (1 if c < 0 else 0)

    return sorted(sites, key=cmp_to_key(compare))


def expected_hull(points: Sequence[IntPoint], site_ids: Iterable[int]) -> tuple[int, ...]:
    """A-05 hull 契約的獨立參考：lexical 最小點起、正 cross 方向、不重複起點、去共線中點。

    以支撐線定義逐步找下一點（每步 O(n²)），不是 Andrew monotone chain。
    空集合為 ()，單點為 (id,)，全共線為 (lexical 最小, lexical 最大)。
    """
    ids = sorted(site_ids)
    if len(ids) <= 1:
        return tuple(ids)
    start = min(ids, key=lambda i: points[i])
    hull = [start]
    current = start
    while True:
        best, best_length = None, 0
        for q in ids:
            if q == current:
                continue
            d = _sub(points[q], points[current])
            if all(_cross(d, _sub(points[r], points[current])) >= 0 for r in ids):
                # 同一支撐線上取最遠點，略過共線中點。
                if best is None or _dot(d, d) > best_length:
                    best, best_length = q, _dot(d, d)
        if best is None or best == start:
            break
        if best in hull:
            raise AssertionError("expected_hull 未回到起點；輸入不一致")
        hull.append(best)
        current = best
    return tuple(hull)
