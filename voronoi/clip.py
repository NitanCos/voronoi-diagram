# Copyright (c) 2026 NitanCos
# NSYSU Design and Analysis of Algorithms — Term Project: Voronoi Diagram (Divide-and-Conquer)

"""繪圖／輸出轉接。D-11 合併只用於輸出，不修改原始 edge。"""

from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from math import floor, gcd, isfinite

from voronoi.geometry import (
    CANVAS_SIZE, EPS, FLOOR_EPS, cross, dot, point_at, scale, sub,
)
from voronoi.model import Edge, Point


type FloatSegment = tuple[Point, Point]
type IntSegment = tuple[int, int, int, int]


@dataclass(frozen=True, slots=True)
class LineInterval:
    """輸出專用的線區間；合併後可能跨 site pair，因此不冒充 Edge。"""

    m: Point
    u: Point
    t0: float
    t1: float


def clip_line(line: Edge | LineInterval) -> FloatSegment | None:
    """Liang–Barsky：將四個邊界不等式與原始參數區間取交集。

    可接受完整直線／射線／有限段；直到求得有限參數才計算端點。
    邊界平行用精確零，避免把極小非零方向錯當平行而遺失遠端交點。
    """
    lo, hi = line.t0, line.t1
    if lo > hi or line.u == (0.0, 0.0):
        raise ValueError("無效的線區間或零方向")
    for origin, direction in zip(line.m, line.u):
        if direction == 0.0:
            if origin < 0.0 or origin > CANVAS_SIZE:
                return None
            continue
        enter, leave = sorted(((0.0 - origin) / direction, (CANVAS_SIZE - origin) / direction))
        lo, hi = max(lo, enter), min(hi, leave)
        if lo >= hi:
            return None
    if not (isfinite(lo) and isfinite(hi)):
        raise ValueError("裁切未得到有限參數；請檢查 edge 方向與區間")

    def bounded(t: float) -> Point:
        values = list(point_at(line.m, line.u, t))
        for axis, (origin, direction) in enumerate(zip(line.m, line.u)):
            if direction != 0.0:
                # 只對裁切限制實際給出的參數設精確邊界；不把靠近邊界的
                # 有限端點整批吸附，避免改變真實位於畫布內的幾何。
                if t == (0.0 - origin) / direction:
                    values[axis] = 0.0
                elif t == (CANVAS_SIZE - origin) / direction:
                    values[axis] = CANVAS_SIZE
        return tuple(min(CANVAS_SIZE, max(0.0, value)) for value in values)

    a, b = bounded(lo), bounded(hi)
    return None if a == b else (a, b)


def drawing_segments(edges: Iterable[Edge]) -> tuple[FloatSegment, ...]:
    """GUI 路徑：只截斷、不合併、不 floor；內部邊界仍保有獨立身份。"""
    return tuple(segment for edge in edges if (segment := clip_line(edge)) is not None)


def merge_collinear(edges: Iterable[Edge]) -> tuple[LineInterval, ...]:
    """D-11：在 float／無限參數下合併共線且有相接端點的區間。

    不因整數化或裁切後相接而合併，也不填補正距離間隙。容差為 EPS。
    正長度重疊但沒有相接端點的區間不額外作 union；完全相同區間去重。
    分組與反覆端點搜尋為 O(E²) baseline 輸出處理，非核心 merge 演算法。
    """
    groups: list[tuple[LineInterval, list[tuple[float, float]]]] = []
    for edge in edges:
        if edge.t0 >= edge.t1:
            continue
        for reference, intervals in groups:
            if abs(cross(reference.u, edge.u)) > EPS:
                continue
            if abs(cross(sub(edge.m, reference.m), reference.u)) > EPS:
                continue
            # 兩者 u 都是單位向量；平行容差內以方向符號換座標。
            sign = 1.0 if dot(reference.u, edge.u) >= 0.0 else -1.0
            offset = dot(sub(edge.m, reference.m), reference.u)
            intervals.append(tuple(sorted((offset + sign * edge.t0, offset + sign * edge.t1))))
            break
        else:
            # 幾何 canonical 方向按端點 lexical 遞增，與 Edge 的 F2 不同；
            # 這僅是輸出轉接，絕不回寫 Edge 的方向。
            sign = 1.0 if edge.u[0] > 0.0 or (edge.u[0] == 0.0 and edge.u[1] > 0.0) else -1.0
            direction = scale(edge.u, sign)
            bounds = tuple(sorted((sign * edge.t0, sign * edge.t1)))
            reference = LineInterval(edge.m, direction, *bounds)
            groups.append((reference, [bounds]))

    merged: list[LineInterval] = []
    for reference, intervals in groups:
        pending: list[tuple[float, float]] = []
        for lo, hi in sorted(set(intervals)):
            # 每次合併刪除一個舊區間，重掃可吸收兩端鏈結；
            # 插入／刪除總共 O(E) 次，每次至多掃 E 個項目。
            i = 0
            while i < len(pending):
                a, b = pending[i]
                touches = (isfinite(hi) and isfinite(a) and abs(hi - a) <= EPS) or (
                    isfinite(b) and isfinite(lo) and abs(b - lo) <= EPS
                )
                if touches:
                    lo, hi = min(lo, a), max(hi, b)
                    pending.pop(i)
                    i = 0
                else:
                    i += 1
            pending.append((lo, hi))
        merged.extend(LineInterval(reference.m, reference.u, lo, hi) for lo, hi in pending)
    return tuple(merged)


def _integer_point(point) -> tuple[int, int] | None:
    x, y = point
    if isfinite(x) and isfinite(y) and x == int(x) and y == int(y):
        return int(x), int(y)
    return None


def line_key(a: tuple[int, int], b: tuple[int, int]) -> tuple[int, int, int]:
    """平分線 (a,b) 的精確直線 (2dx)x+(2dy)y=|b|²−|a|²；三係數以 gcd 約分，第一個非零法向分量為正（規格 §11）。"""
    dx, dy = b[0] - a[0], b[1] - a[1]
    p, q, r = 2 * dx, 2 * dy, b[0] * b[0] + b[1] * b[1] - a[0] * a[0] - a[1] * a[1]
    g = gcd(gcd(p, q), r)
    p, q, r = p // g, q // g, r // g
    if p < 0 or (p == 0 and q < 0):
        p, q, r = -p, -q, -r
    return p, q, r


def _chain_safe(ordered: Sequence[tuple[float, float]]) -> bool:
    """線性串接與舊版 merge_collinear 的組內合併等價的充分條件：每段長度 > 3·EPS，相鄰兩段重疊不超過 EPS。

    成立時，新區間只可能與「最後一段 run」的末端相接，且合併後不會再與更早的 run 相接（DESIGN「輸出快速路徑」）。
    """
    for index, (lo, hi) in enumerate(ordered):
        if not hi - lo > 3 * EPS:
            return False
        if index and not lo >= ordered[index - 1][1] - EPS:
            return False
    return True


def _merge_exact_group(group: list[Edge]) -> list[LineInterval]:
    """同一精確直線的 edges（輸入順序）：參考線與參數換算逐式沿用 merge_collinear，組內排序後線性串接。"""
    first = group[0]
    sign = 1.0 if first.u[0] > 0.0 or (first.u[0] == 0.0 and first.u[1] > 0.0) else -1.0
    direction = scale(first.u, sign)
    bounds = tuple(sorted((sign * first.t0, sign * first.t1)))
    reference = LineInterval(first.m, direction, *bounds)
    intervals = [bounds]
    for edge in group[1:]:
        # 與 merge_collinear 相同的容差前提；不成立時（不應發生）整組交給舊實作。
        if abs(cross(reference.u, edge.u)) > EPS or abs(cross(sub(edge.m, reference.m), reference.u)) > EPS:
            return list(merge_collinear(group))
        sign = 1.0 if dot(reference.u, edge.u) >= 0.0 else -1.0
        offset = dot(sub(edge.m, reference.m), reference.u)
        intervals.append(tuple(sorted((offset + sign * edge.t0, offset + sign * edge.t1))))
    ordered = sorted(set(intervals))
    if not _chain_safe(ordered):
        # 重疊或極短區間：舊版的反覆合併與處理順序有關，這一組改用舊實作（只影響本組，結果逐項相同）。
        return list(merge_collinear(group))
    merged: list[LineInterval] = []
    lo, hi = ordered[0]
    for a, b in ordered[1:]:
        touches = (isfinite(b) and isfinite(lo) and abs(b - lo) <= EPS) or (
            isfinite(hi) and isfinite(a) and abs(hi - a) <= EPS
        )
        if touches:
            lo, hi = min(lo, a), max(hi, b)
        else:
            merged.append(LineInterval(reference.m, reference.u, lo, hi))
            lo, hi = a, b
    merged.append(LineInterval(reference.m, reference.u, lo, hi))
    return merged


def merge_collinear_exact(edges: Iterable[Edge], points: Sequence[Point]) -> tuple[LineInterval, ...]:
    """D-11 的快速路徑（規格 §11，P2-D6）：以精確整數直線分組，組內排序後線性掃描。

    分組與組內排序為 O(E log E)。組內不符合 `_chain_safe` 的組退回舊實作：實測未觸發（2D-4 benchmark 與學生端
    獨立檢查 270 個 diagram、153417 組皆為 0 次）；極短 edge 可能觸發該組退回，成本為該組大小 g 的 O(g²)，
    結果仍逐 token 相同。

    分組以 (直線 key, 輸入順序) 排序完成，不用 dict；同一組的 float 參考線取輸入順序中的第一條 edge，
    參數換算與排序使用與 merge_collinear 相同的 float 運算。「首尾相接」沿用 EPS 條件，不做一般的重疊 union；
    組內不符合 `_chain_safe` 時該組退回舊實作。edge 端點 site 不是整數座標時，整體退回 merge_collinear。
    """
    edges = list(edges)
    items = []
    for index, edge in enumerate(edges):
        if edge.t0 >= edge.t1:
            continue
        a, b = _integer_point(points[edge.site_a]), _integer_point(points[edge.site_b])
        if a is None or b is None or a == b:
            return merge_collinear(edges)
        items.append((line_key(a, b), index, edge))
    items.sort(key=lambda item: (item[0], item[1]))
    merged: list[LineInterval] = []
    start = 0
    while start < len(items):
        end = start
        while end < len(items) and items[end][0] == items[start][0]:
            end += 1
        merged.extend(_merge_exact_group([edge for _, _, edge in items[start:end]]))
        start = end
    return tuple(merged)


def output_segments(edges: Iterable[Edge], *, points: Sequence[Point] | None = None) -> tuple[IntSegment, ...]:
    """先 float 合併→截斷→floor→端點方向→去零長／重複→排序。

    傳入 `points`（edge 的 site 座標表）時使用快速路徑 `merge_collinear_exact`（O(E log E)，退回舊實作的組另加
    該組的 O(g²)，見該函式說明）；未傳入時使用舊的 `merge_collinear`，O(E²)。兩者輸出逐 token 相同
    （tests/test_output_fast_path.py）。
    """
    segments: set[IntSegment] = set()
    lines = merge_collinear(edges) if points is None else merge_collinear_exact(edges, points)
    for line in lines:
        clipped = clip_line(line)
        if clipped is None:
            continue
        # FLOOR_EPS 僅保護近整數的浮點殘差；不使用較大的幾何 EPS 取整。
        a, b = sorted(tuple(floor(value + FLOOR_EPS) for value in point) for point in clipped)
        if a != b:
            segments.add((*a, *b))
    return tuple(sorted(segments))
