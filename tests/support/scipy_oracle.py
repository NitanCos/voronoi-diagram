# Copyright (c) 2026 NitanCos
# NSYSU Design and Analysis of Algorithms — Term Project: Voronoi Diagram (Divide-and-Conquer)

"""scipy oracle（A-04 輔助比對，只用於一般位置的較大隨機測資）。

`scipy.spatial.Voronoi` 的 ridge 依 site pair 配對；無限 ridge 由有限 vertex 沿
該 hull 邊的外法向量延伸成射線。雙方以**相同**的畫布裁切（本模組自備的 Liang–Barsky，
不使用 voronoi.clip）後、不取整，比較每個 site pair 的裁切線段。

共圓等退化輸入下 Qhull 的結果不唯一，`require_general_position` 會以精確整數
incircle 檢查 Delaunay 三角形並拒絕這類輸入；退化輸入一律改用精確參考解。
"""

from collections.abc import Sequence
from math import hypot, inf

from tests.support.exact_vd import IntPoint, as_int_points
from voronoi.model import VoronoiDiagram

CANVAS = 600.0
SEGMENT_TOL = 1e-6
MIN_LENGTH = 1e-6

type Segment = tuple[tuple[float, float], tuple[float, float]]


def clip_parametric(px, py, dx, dy, t0, t1) -> Segment | None:
    """p(t)=(px,py)+t(dx,dy)，t∈[t0,t1]，裁到 [0,600]²；長度不足 MIN_LENGTH 視為無。"""
    for p, q in ((-dx, px), (dx, CANVAS - px), (-dy, py), (dy, CANVAS - py)):
        if p == 0:
            if q < 0:
                return None
            continue
        r = q / p
        if p < 0:
            t0 = max(t0, r)
        else:
            t1 = min(t1, r)
        if t0 > t1:
            return None
    start = (px + t0 * dx, py + t0 * dy)
    end = (px + t1 * dx, py + t1 * dy)
    if hypot(end[0] - start[0], end[1] - start[1]) < MIN_LENGTH:
        return None
    return (start, end) if start <= end else (end, start)


def engine_segments(diagram: VoronoiDiagram) -> dict[tuple[int, int], Segment]:
    result = {}
    for edge in diagram.edges:
        segment = clip_parametric(*edge.m, *edge.u, edge.t0, edge.t1)
        if segment is not None:
            result[(edge.site_a, edge.site_b)] = segment
    return result


def _orient(p: IntPoint, q: IntPoint, r: IntPoint) -> int:
    return (q[0] - p[0]) * (r[1] - p[1]) - (q[1] - p[1]) * (r[0] - p[0])


def _incircle(a: IntPoint, b: IntPoint, c: IntPoint, d: IntPoint) -> int:
    rows = []
    for p in (a, b, c):
        x, y = p[0] - d[0], p[1] - d[1]
        rows.append((x, y, x * x + y * y))
    (ax, ay, aw), (bx, by, bw), (cx, cy, cw) = rows
    return ax * (by * cw - bw * cy) - ay * (bx * cw - bw * cx) + aw * (bx * cy - by * cx)


def general_position_problem(points: Sequence[IntPoint]) -> str | None:
    """回傳退化原因（全共線、Delaunay 圓上有第四點），一般位置則回傳 None。"""
    import numpy as np
    from scipy.spatial import Delaunay

    if len(points) < 3 or all(_orient(points[0], points[1], r) == 0 for r in points[2:]):
        return "全共線或點數不足"
    triangulation = Delaunay(np.array(points, dtype=float))
    for simplex in triangulation.simplices:
        i, j, k = (int(v) for v in simplex)
        if _orient(points[i], points[j], points[k]) == 0:
            return f"Delaunay 退化三角形 {points[i]} {points[j]} {points[k]}"
        for r, p in enumerate(points):
            if r in (i, j, k):
                continue
            if _incircle(points[i], points[j], points[k], p) == 0:
                return f"共圓：{points[i]} {points[j]} {points[k]} {p}"
    return None


def cocircular_delaunay_neighbors(points: Sequence[IntPoint]) -> set[IntPoint]:
    """相鄰 Delaunay 三角形的對頂點落在外接圓上時，回傳該對頂點集合（O(T)，供大型點集使用）。

    共圓且圓內無點的 k≥4 點必被三角化成凸多邊形，至少一對相鄰三角形的對頂點在圓上，
    因此只檢查相鄰三角形即可發現 general_position_problem 的共圓情況。
    """
    import numpy as np
    from scipy.spatial import Delaunay

    triangulation = Delaunay(np.array(points, dtype=float))
    bad: set[IntPoint] = set()
    for index, simplex in enumerate(triangulation.simplices):
        a, b, c = (tuple(points[int(v)]) for v in simplex)
        for neighbor in triangulation.neighbors[index]:
            if neighbor <= index:
                continue
            for v in triangulation.simplices[neighbor]:
                p = tuple(points[int(v)])
                if p not in (a, b, c) and _incircle(a, b, c, p) == 0:
                    bad.add(p)
    return bad


def scipy_segments(points: Sequence[Sequence[float]]) -> dict[tuple[int, int], Segment]:
    """points 須已排序去重；回傳 {(a,b): 裁切線段}，index 同 points。"""
    import numpy as np
    from scipy.spatial import Voronoi

    ints = as_int_points(points)
    vor = Voronoi(np.array(ints, dtype=float))
    result = {}
    for (i, j), ridge in zip(vor.ridge_points, vor.ridge_vertices):
        a, b = sorted((int(i), int(j)))
        finite = [v for v in ridge if v >= 0]
        if len(finite) == 2:
            v0, v1 = vor.vertices[finite[0]], vor.vertices[finite[1]]
            dx, dy = v1[0] - v0[0], v1[1] - v0[1]
            segment = clip_parametric(float(v0[0]), float(v0[1]), float(dx), float(dy), 0.0, 1.0)
        elif len(finite) == 1:
            v = vor.vertices[finite[0]]
            pa, pb = ints[a], ints[b]
            nx, ny = -(pb[1] - pa[1]), pb[0] - pa[0]
            # 外法向量：指向沒有其他 site 的一側（a、b 為相鄰 hull 頂點）。
            side = next(
                (_orient(pa, pb, r) for r in ints if _orient(pa, pb, r) != 0), 0
            )
            if side > 0:
                nx, ny = -nx, -ny
            segment = clip_parametric(float(v[0]), float(v[1]), float(nx), float(ny), 0.0, inf)
        else:
            raise ValueError("scipy ridge 沒有有限 vertex；輸入不是一般位置")
        if segment is not None:
            result[(a, b)] = segment
    return result


def same_segment(expected: Segment, actual: Segment) -> bool:
    """兩種端點順序任一在 SEGMENT_TOL 內即一致。

    clip_parametric 以 tuple 比較決定端點順序；近垂直／水平線段上 scipy 的浮點誤差
    （例如 x=3.5 與 3.5000000000000004）可使順序反轉，不能只比對同序端點。
    """

    def within(e: Segment, a: Segment) -> bool:
        return all(abs(x - y) <= SEGMENT_TOL for pe, pa in zip(e, a) for x, y in zip(pe, pa))

    return within(expected, actual) or within(expected, (actual[1], actual[0]))


def compare_clipped(
    points: Sequence[IntPoint],
    expected: dict[tuple[int, int], Segment],
    actual: dict[tuple[int, int], Segment],
) -> list[str]:
    diffs = []
    for pair in sorted(set(expected) | set(actual)):
        e, a = expected.get(pair), actual.get(pair)
        label = f"pair {pair} sites {points[pair[0]]}–{points[pair[1]]}"
        if a is None:
            diffs.append(f"缺少裁切線段 {label}：scipy {e}")
        elif e is None:
            diffs.append(f"多出裁切線段 {label}：engine {a}")
        elif not same_segment(e, a):
            diffs.append(f"裁切線段不符 {label}：scipy {e}，engine {a}")
    return diffs


def compare_with_scipy(diagram: VoronoiDiagram) -> list[str]:
    points = as_int_points(diagram.points)
    if tuple(diagram.site_ids) != tuple(range(len(points))):
        raise ValueError("scipy 比對只用於完整的最終 diagram")
    return compare_clipped(points, scipy_segments(points), engine_segments(diagram))

