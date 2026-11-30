# Copyright (c) 2026 NitanCos
# NSYSU Design and Analysis of Algorithms — Term Project: Voronoi Diagram (Divide-and-Conquer)

"""比對器：engine 的 raw Edge（未截斷、未 floor、未 D-11 合併）對精確參考解（A-04 主要裁判）。

依 site pair 配對；區間端點換成座標後，以 site 座標尺度的容差比較：
`ATOL + RTOL·max(1, |座標|)`。容差只吸收公開 float 轉接（t=(N/D)·|w|，A-03 第 6 款）
的捨入，遠小於任何兩個相異整數 site 的距離；不代表 engine 可以用容差做拓撲判斷。
輸出層的 token 比對（sample_a／b）另外進行，不在本模組。
"""

from collections.abc import Sequence
from math import hypot, isfinite, isnan

from tests.support.exact_vd import (
    ExactEdge,
    IntPoint,
    as_int_points,
    direction,
    endpoints,
    exact_edges,
)
from voronoi.model import Edge, VoronoiDiagram

ATOL = 1e-7
RTOL = 1e-11
SHAPE_TOL = 1e-9


def coordinate_tolerance(reference: Sequence[float]) -> float:
    return ATOL + RTOL * max(1.0, abs(reference[0]), abs(reference[1]))


def close(actual: Sequence[float], reference: Sequence[float]) -> bool:
    tol = coordinate_tolerance(reference)
    return abs(actual[0] - reference[0]) <= tol and abs(actual[1] - reference[1]) <= tol


def edge_point(edge: Edge, t: float) -> tuple[float, float]:
    return (edge.m[0] + t * edge.u[0], edge.m[1] + t * edge.u[1])


def float_endpoints(edge: Edge) -> tuple[tuple[float, float] | None, tuple[float, float] | None]:
    start = edge_point(edge, edge.t0) if isfinite(edge.t0) else None
    end = edge_point(edge, edge.t1) if isfinite(edge.t1) else None
    return start, end


def fmt(p) -> str:
    if p is None:
        return "∞"
    return f"({float(p[0])!r}, {float(p[1])!r})"


def pair_label(points: Sequence[IntPoint], a: int, b: int) -> str:
    return f"pair ({a},{b}) sites {points[a]}–{points[b]}"


def edge_label(points: Sequence[IntPoint], edge: Edge) -> str:
    owners = f"({edge.site_a},{edge.site_b})"
    try:
        sites = f" sites {points[edge.site_a]}–{points[edge.site_b]}"
    except (IndexError, TypeError):
        sites = ""
    return f"edge {owners}{sites} m={edge.m} u={edge.u} t=[{edge.t0!r}, {edge.t1!r}]"


def edge_shape_errors(points: Sequence[IntPoint], site_ids: Sequence[int], edge: Edge) -> list[str]:
    """F2 契約：site_a<site_b、兩者屬本子問題、m 為中點、u 為 w/|w|、t0<t1、非 NaN。"""
    label = edge_label(points, edge)
    ids = set(site_ids)
    a, b = edge.site_a, edge.site_b
    if not (isinstance(a, int) and isinstance(b, int)) or a not in ids or b not in ids:
        return [f"{label}: owner index 不在本子問題 site_ids {tuple(site_ids)}"]
    errors = []
    if not a < b:
        errors.append(f"{label}: 違反 F2，site_a 必須 < site_b")
        return errors
    values = (*edge.m, *edge.u, edge.t0, edge.t1)
    if any(isnan(v) for v in values) or not all(isfinite(v) for v in (*edge.m, *edge.u)):
        return [f"{label}: m／u 非有限或含 NaN"]
    pa, pb = points[a], points[b]
    mx, my = (pa[0] + pb[0]) / 2, (pa[1] + pb[1]) / 2
    if abs(edge.m[0] - mx) > SHAPE_TOL or abs(edge.m[1] - my) > SHAPE_TOL:
        errors.append(f"{label}: m 應為兩 site 中點 ({mx!r}, {my!r})")
    w = direction(pa, pb)
    length = hypot(*w)
    ux, uy = w[0] / length, w[1] / length
    if abs(edge.u[0] - ux) > SHAPE_TOL or abs(edge.u[1] - uy) > SHAPE_TOL:
        errors.append(f"{label}: u 應為 F2 方向 ({ux!r}, {uy!r})")
    if not edge.t0 < edge.t1:
        errors.append(f"{label}: 區間必須 t0 < t1（空區間與單點區間應刪除）")
    return errors


def compare_edges(
    points: Sequence[IntPoint],
    site_ids: Sequence[int],
    edges: Sequence[Edge],
    reference: dict[tuple[int, int], ExactEdge],
) -> list[str]:
    """回傳差異清單；空清單表示一致。"""
    diffs: list[str] = []
    actual: dict[tuple[int, int], Edge] = {}
    for edge in edges:
        shape = edge_shape_errors(points, site_ids, edge)
        if shape:
            diffs.extend(shape)
            continue
        key = (edge.site_a, edge.site_b)
        if key in actual:
            diffs.append(f"{edge_label(points, edge)}: 同一 site pair 出現兩條 edge")
            continue
        actual[key] = edge
    shaped_bad = {(e.site_a, e.site_b) for e in edges} - set(actual)
    for key in sorted(set(reference) | set(actual)):
        ref = reference.get(key)
        got = actual.get(key)
        if got is None:
            if key in shaped_bad:
                continue
            start, end = endpoints(points, ref)
            diffs.append(f"缺少 edge {pair_label(points, *key)}：預期 {fmt(start)} → {fmt(end)}")
            continue
        if ref is None:
            start, end = float_endpoints(got)
            diffs.append(f"多出不存在的 edge {pair_label(points, *key)}：實際 {fmt(start)} → {fmt(end)}")
            continue
        expected = endpoints(points, ref)
        observed = float_endpoints(got)
        for side, exp, obs in zip(("起點 t0", "終點 t1"), expected, observed):
            if exp is None and obs is None:
                continue
            if exp is None or obs is None or not close(obs, (float(exp[0]), float(exp[1]))):
                diffs.append(
                    f"區間不符 {pair_label(points, *key)} 的{side}：預期 {fmt(exp)}，實際 {fmt(obs)}"
                    f"（完整：預期 {fmt(expected[0])} → {fmt(expected[1])}，"
                    f"實際 {fmt(observed[0])} → {fmt(observed[1])}）"
                )
    return diffs


def compare_to_reference(diagram: VoronoiDiagram) -> list[str]:
    """以 diagram.site_ids 子集合的精確參考解比對 diagram.edges。"""
    points = as_int_points(diagram.points)
    reference = exact_edges(points, diagram.site_ids)
    return compare_edges(points, diagram.site_ids, diagram.edges, reference)
