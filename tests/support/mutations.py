# Copyright (c) 2026 NitanCos
# NSYSU Design and Analysis of Algorithms — Term Project: Voronoi Diagram (Divide-and-Conquer)

"""對正確 VD 做的破壞（突變），用來證明比對器與不變量檢查會判定失敗。"""

from collections.abc import Iterator
from dataclasses import replace
from fractions import Fraction
from math import inf, isfinite

from tests.support.exact_vd import ExactEdge, as_int_points, float_parameters
from voronoi.model import Edge, VoronoiDiagram

EXTEND_BY = 37.0


def _with_edges(diagram: VoronoiDiagram, edges) -> VoronoiDiagram:
    return replace(diagram, edges=tuple(edges))


def delete_edge(diagram: VoronoiDiagram, index: int) -> VoronoiDiagram:
    edges = list(diagram.edges)
    del edges[index]
    return _with_edges(diagram, edges)


def extend_edge(diagram: VoronoiDiagram, index: int) -> VoronoiDiagram | None:
    """把有限端延長 EXTEND_BY（座標單位）；沒有有限端時回傳 None。"""
    edge = diagram.edges[index]
    if isfinite(edge.t1):
        mutated = replace(edge, t1=edge.t1 + EXTEND_BY)
    elif isfinite(edge.t0):
        mutated = replace(edge, t0=edge.t0 - EXTEND_BY)
    else:
        return None
    edges = list(diagram.edges)
    edges[index] = mutated
    return _with_edges(diagram, edges)


def ray_to_line(diagram: VoronoiDiagram, index: int) -> VoronoiDiagram | None:
    """恰有一端無界的射線改成完整直線；其他情況回傳 None。"""
    edge = diagram.edges[index]
    if isfinite(edge.t0) == isfinite(edge.t1):
        return None
    edges = list(diagram.edges)
    edges[index] = replace(edge, t0=-inf, t1=inf)
    return _with_edges(diagram, edges)


def reverse_sites(diagram: VoronoiDiagram, index: int) -> VoronoiDiagram:
    """交換同一條 edge 的 site_a／site_b（幾何不變）。"""
    edge = diagram.edges[index]
    edges = list(diagram.edges)
    edges[index] = replace(edge, site_a=edge.site_b, site_b=edge.site_a)
    return _with_edges(diagram, edges)


def exchange_sites(diagram: VoronoiDiagram, i: int, j: int) -> VoronoiDiagram:
    """兩條 edge 互換 owner pair（幾何不變）。"""
    edges = list(diagram.edges)
    ei, ej = edges[i], edges[j]
    edges[i] = replace(ei, site_a=ej.site_a, site_b=ej.site_b)
    edges[j] = replace(ej, site_a=ei.site_a, site_b=ei.site_b)
    return _with_edges(diagram, edges)


def add_edge(diagram: VoronoiDiagram, a: int, b: int, lo, hi) -> VoronoiDiagram:
    """加入一條不存在 pair 的 F2 平分線片段（lo／hi 為 s 參數，None 表示無界）。"""
    points = as_int_points(diagram.points)
    m, u, t0, t1 = float_parameters(points, ExactEdge(a, b, lo, hi))
    return _with_edges(diagram, (*diagram.edges, Edge(a, b, m, u, t0, t1)))


def all_mutations(diagram: VoronoiDiagram) -> Iterator[tuple[str, str, VoronoiDiagram]]:
    """產生 (種類, 說明, 突變後 VD)；種類為五大類之一。"""
    edges = diagram.edges
    for i, edge in enumerate(edges):
        label = f"edge#{i}({edge.site_a},{edge.site_b})"
        yield "delete", f"刪除 {label}", delete_edge(diagram, i)
        extended = extend_edge(diagram, i)
        if extended is not None:
            yield "extend", f"延長 {label} 的有限端 {EXTEND_BY}", extended
        line = ray_to_line(diagram, i)
        if line is not None:
            yield "ray_to_line", f"{label} 射線改完整直線", line
        yield "swap_sites", f"{label} 交換 site_a／site_b", reverse_sites(diagram, i)
        for j in range(i + 1, len(edges)):
            if {edge.site_a, edge.site_b} != {edges[j].site_a, edges[j].site_b}:
                yield "swap_sites", f"{label} 與 edge#{j} 互換 owners", exchange_sites(diagram, i, j)
    for i, edge in enumerate(edges):
        # 既有 pair 的平分線上、真實區間之外的一段（同 pair 第二條 edge，亦不存在）
        if isfinite(edge.t1):
            extra = replace(edge, t0=edge.t1 + 10.0, t1=edge.t1 + 50.0)
        elif isfinite(edge.t0):
            extra = replace(edge, t0=edge.t0 - 50.0, t1=edge.t0 - 10.0)
        else:
            continue
        yield "add", f"在 edge#{i}({edge.site_a},{edge.site_b}) 區間外加一段", _with_edges(diagram, (*edges, extra))
    present = {(e.site_a, e.site_b) for e in edges}
    ids = diagram.site_ids
    for x in range(len(ids)):
        for y in range(x + 1, len(ids)):
            pair = (ids[x], ids[y])
            if pair in present:
                continue
            yield "add", f"加入不存在的 pair {pair} 完整直線", add_edge(diagram, *pair, None, None)
            yield "add", f"加入不存在的 pair {pair} 中點附近片段", add_edge(
                diagram, *pair, Fraction(-1, 20), Fraction(1, 20)
            )


def diagram_from_reference(points, site_ids, reference: dict) -> VoronoiDiagram:
    """把精確參考解轉成公開 VoronoiDiagram（hull 以空 tuple 代替；本模組不檢查 hull）。"""
    ints = as_int_points(points)
    edges = []
    for pair, exact in sorted(reference.items()):
        m, u, t0, t1 = float_parameters(ints, exact)
        edges.append(Edge(pair[0], pair[1], m, u, t0, t1))
    return VoronoiDiagram(tuple(points), tuple(site_ids), tuple(edges), ())
