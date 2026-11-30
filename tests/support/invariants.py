# Copyright (c) 2026 NitanCos
# NSYSU Design and Analysis of Algorithms — Term Project: Voronoi Diagram (Divide-and-Conquer)

"""不依賴參考解的不變量檢查（AMENDMENTS A-04：soundness 對 raw edge，不對輸出）。

1. Edge 形狀符合 F2；同一 site pair 不重複。
2. 每條 raw edge 的有限樣本點：落在兩 owner 的精確平分線上（樣本以 m + s·w 建立，
   s = t/|w|），且沒有其他 site 嚴格更近（Δ_k = A_k − B_k·s ≥ −容差）。
3. 每個有限端點是 Voronoi vertex：以端點兩 owner 與第三 site 的**精確外心**對應，
   該點至少與 3 個 site 等距、沒有 site 更近（精確 Fraction 判定）。
4. Vertex 的局部完整性：依極角排列等距 sites，每對循環相鄰 sites 恰有一條以該 vertex
   為端點的 edge；非相鄰 pair 不得有 edge 以該 vertex 為端點。
5. 至少兩個 site 時，每個 site 至少有一條 edge；且 site 與其最近鄰的中點必在兩者 edge 內部。
6. HP：片段在事件點連續、首段自 −∞、末段至 +∞、無零長；merge 後的跨左右 edge 恰為 HP。

樣本的 float 誤差相對量級約 1e-16，容差取 1e-9 相對量級，遠大於捨入但遠小於任何
真實違規（整數 site 的非零 Δ 至少為 1/|D|，|D| ≤ 1.44e6）。
"""

from collections.abc import Sequence
from fractions import Fraction
from math import hypot, isfinite

from tests.support.compare import (
    close,
    edge_label,
    edge_point,
    edge_shape_errors,
    float_endpoints,
    fmt,
)
from tests.support.exact_vd import (
    IntPoint,
    angular_order,
    as_int_points,
    circumcenter_parts,
    coefficients,
    direction,
    squared_distance,
)
from voronoi.model import Edge, VoronoiDiagram

SAMPLE_REL_TOL = 1e-9
RAY_STEPS = (1e-3, 1.0, 10.0, 100.0, 1e3, 1e4, 1e6, 1e8)
FRACTIONS = (0.25, 0.5, 0.75)


def sample_parameters(edge: Edge) -> list[float]:
    """不含端點的有限樣本 t（端點由 vertex 檢查精確處理）。"""
    t0, t1 = edge.t0, edge.t1
    if isfinite(t0) and isfinite(t1):
        return [t0 + f * (t1 - t0) for f in FRACTIONS]
    if isfinite(t0):
        return [t0 + step for step in RAY_STEPS]
    if isfinite(t1):
        return [t1 - step for step in RAY_STEPS]
    return [0.0, *(step for step in RAY_STEPS), *(-step for step in RAY_STEPS)]


def _sample_errors(points: Sequence[IntPoint], site_ids: Sequence[int], edge: Edge) -> list[str]:
    a, b = edge.site_a, edge.site_b
    pa, pb = points[a], points[b]
    length = hypot(*direction(pa, pb))
    errors = []
    for t in sample_parameters(edge):
        s = t / length
        for k in site_ids:
            if k == a or k == b:
                continue
            big_a, big_b = coefficients(pa, pb, points[k])
            delta = big_a - big_b * s
            tol = SAMPLE_REL_TOL * (abs(big_a) + abs(big_b * s)) + SAMPLE_REL_TOL
            if delta < -tol:
                p = edge_point(edge, t)
                errors.append(
                    f"{edge_label(points, edge)}: 樣本 t={t!r} 點 {fmt(p)} 上 site {k} {points[k]} "
                    f"比 owner 更近（Δ={delta!r}）"
                )
                return errors  # 每條 edge 回報第一個違規即可
    return errors


def _match_vertex(points, site_ids, edge, p):
    """找使外心(a,b,c) 與端點 p 一致的第三 site；回傳精確外心或 None。"""
    a, b = edge.site_a, edge.site_b
    best = None
    best_gap = None
    for c in site_ids:
        if c == a or c == b:
            continue
        parts = circumcenter_parts(points[a], points[b], points[c])
        if parts is None:
            continue
        approx = (parts[0] / parts[2], parts[1] / parts[2])
        if close(p, approx):
            gap = max(abs(p[0] - approx[0]), abs(p[1] - approx[1]))
            if best_gap is None or gap < best_gap:
                best, best_gap = parts, gap
    if best is None:
        return None
    return (Fraction(best[0], best[2]), Fraction(best[1], best[2]))


def check_invariants(diagram: VoronoiDiagram) -> list[str]:
    points = as_int_points(diagram.points)
    ids = tuple(diagram.site_ids)
    errors: list[str] = []
    if list(ids) != sorted(set(ids)):
        errors.append(f"site_ids 必須遞增且不重複：{ids}")
    good: list[Edge] = []
    seen: set[tuple[int, int]] = set()
    for edge in diagram.edges:
        shape = edge_shape_errors(points, ids, edge)
        if shape:
            errors.extend(shape)
            continue
        key = (edge.site_a, edge.site_b)
        if key in seen:
            errors.append(f"{edge_label(points, edge)}: 同一 site pair 出現兩條 edge")
            continue
        seen.add(key)
        good.append(edge)

    for edge in good:
        errors.extend(_sample_errors(points, ids, edge))

    # Vertex：精確外心、等距集合、無更近 site、局部完整性。
    vertices: dict[tuple[Fraction, Fraction], Fraction] = {}
    for edge in good:
        for p in float_endpoints(edge):
            if p is None:
                continue
            center = _match_vertex(points, ids, edge, p)
            if center is None:
                errors.append(
                    f"{edge_label(points, edge)}: 端點 {fmt(p)} 不是 owners 與任何第三 site 的外心"
                    "（不是 Voronoi vertex）"
                )
                continue
            vertices[center] = squared_distance(center, points[edge.site_a])
    for center, radius in vertices.items():
        approx = (float(center[0]), float(center[1]))
        distances = {k: squared_distance(center, points[k]) for k in ids}
        closer = [k for k in ids if distances[k] < radius]
        if closer:
            errors.append(f"vertex {fmt(center)}: sites {[(k, points[k]) for k in closer]} 比 edge owners 更近")
            continue
        tie = [k for k in ids if distances[k] == radius]
        order = angular_order(center, tie, points)
        expected_pairs = {tuple(sorted((order[i], order[(i + 1) % len(order)]))) for i in range(len(order))}
        incident = [e for e in good if any(q is not None and close(q, approx) for q in float_endpoints(e))]
        got_pairs = {(e.site_a, e.site_b) for e in incident}
        for pair in sorted(expected_pairs - got_pairs):
            errors.append(
                f"vertex {fmt(center)}（等距 sites {[points[k] for k in order]}）："
                f"缺少以此 vertex 為端點的 edge ({pair[0]},{pair[1]}) {points[pair[0]]}–{points[pair[1]]}"
            )
        for pair in sorted(got_pairs - expected_pairs):
            errors.append(
                f"vertex {fmt(center)}：edge ({pair[0]},{pair[1]}) 的 owners 在等距圓上不相鄰，"
                "不應以此 vertex 為端點"
            )

    # 最近鄰 edge：site k 與其最近鄰 j 的中點到其他 site 都嚴格更遠（三角不等式），
    # 故 edge (k,j) 必存在，且中點 m（s=0）位於區間內部 t0 < 0 < t1。
    by_pair = {(e.site_a, e.site_b): e for e in good}
    for k in ids:
        others = [j for j in ids if j != k]
        if not others:
            continue
        def d2(j):
            return (points[j][0] - points[k][0]) ** 2 + (points[j][1] - points[k][1]) ** 2
        nearest = min(d2(j) for j in others)
        for j in others:
            if d2(j) != nearest or j < k:
                continue
            edge = by_pair.get((k, j))
            if edge is None or not edge.t0 < 0 < edge.t1:
                errors.append(
                    f"最近鄰 sites {k} {points[k]} 與 {j} {points[j]}：兩者中點必在其 edge 內部，"
                    f"實際 edge {edge}"
                )

    if len(ids) >= 2:
        touched = {e.site_a for e in diagram.edges} | {e.site_b for e in diagram.edges}
        for k in ids:
            if k not in touched:
                errors.append(f"site {k} {points[k]} 沒有任何 edge（cell 邊界不可能為空）")
    return errors


def check_hp(
    hp: Sequence[Edge],
    left_ids: Sequence[int],
    right_ids: Sequence[int],
    merged: VoronoiDiagram,
) -> list[str]:
    """HP 片段的連續性與 merge 後跨左右 edge 的一致性。"""
    points = as_int_points(merged.points)
    left, right = set(left_ids), set(right_ids)
    errors: list[str] = []
    if not hp:
        return ["HP 為空：左右子集合皆非空時至少要有一段"]
    for edge in hp:
        errors.extend(f"HP {msg}" for msg in edge_shape_errors(points, tuple(sorted(left | right)), edge))
        if edge.site_a not in left or edge.site_b not in right:
            errors.append(f"HP {edge_label(points, edge)}: 應為 (左 site, 右 site)")
    if errors:
        return errors
    if isfinite(hp[0].t0):
        errors.append(f"HP 首段應從 t=-inf 開始：{edge_label(points, hp[0])}")
    if isfinite(hp[-1].t1):
        errors.append(f"HP 末段應到 t=+inf：{edge_label(points, hp[-1])}")
    pairs = [(e.site_a, e.site_b) for e in hp]
    if len(set(pairs)) != len(pairs):
        errors.append(f"HP 的 site pair 重複出現：{pairs}")
    for previous, current in zip(hp, hp[1:]):
        if not (isfinite(previous.t1) and isfinite(current.t0)):
            errors.append(
                f"HP 中間片段必須有有限端點：{edge_label(points, previous)} → {edge_label(points, current)}"
            )
            continue
        end = edge_point(previous, previous.t1)
        start = edge_point(current, current.t0)
        if not close(start, end):
            errors.append(
                f"HP 不連續：{edge_label(points, previous)} 結束於 {fmt(end)}，"
                f"下一段 {edge_label(points, current)} 起於 {fmt(start)}"
            )
    cross = {
        (e.site_a, e.site_b): e
        for e in merged.edges
        if (e.site_a in left and e.site_b in right) or (e.site_a in right and e.site_b in left)
    }
    hp_by_pair = dict(zip(pairs, hp))
    for pair in sorted(set(cross) - set(hp_by_pair)):
        errors.append(f"merge 後的跨左右 edge {pair} 不在 HP 中")
    for pair in sorted(set(hp_by_pair) - set(cross)):
        errors.append(f"HP 片段 {pair} 不在 merge 後的 diagram 中")
    for pair in sorted(set(cross) & set(hp_by_pair)):
        got, want = float_endpoints(cross[pair]), float_endpoints(hp_by_pair[pair])
        same = all(
            (g is None and w is None) or (g is not None and w is not None and close(g, w))
            for g, w in zip(got, want)
        )
        if not same:
            errors.append(f"跨左右 edge {pair} 與 HP 片段區間不同：diagram {got}，HP {want}")
    return errors


def check_snapshot_types(diagram: VoronoiDiagram) -> list[str]:
    """快照集合必須是 tuple（不可變），避免 engine 之後就地修改已 yield 的內容。"""
    errors = []
    for name in ("points", "site_ids", "edges", "hull"):
        value = getattr(diagram, name)
        if not isinstance(value, tuple):
            errors.append(f"VoronoiDiagram.{name} 必須是 tuple，實際 {type(value).__name__}")
    if isinstance(diagram.points, tuple):
        for p in diagram.points:
            if not isinstance(p, tuple):
                errors.append(f"points 元素必須是 tuple：{p!r}")
                break
    for edge in diagram.edges if isinstance(diagram.edges, tuple) else ():
        if not isinstance(edge, Edge) or not isinstance(edge.m, tuple) or not isinstance(edge.u, tuple):
            errors.append(f"edges 元素必須是 Edge 且 m／u 為 tuple：{edge!r}")
            break
    return errors
