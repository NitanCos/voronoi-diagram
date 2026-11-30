# Copyright (c) 2026 NitanCos
# NSYSU Design and Analysis of Algorithms — Term Project: Voronoi Diagram (Divide-and-Conquer)

"""標準函式庫幾何工具；座標 y 向下，不含 hull 或 VD 建構。"""

from collections.abc import Sequence
from math import hypot, inf, isfinite

from voronoi.model import Edge, Point

# 座標／距離／單位方向的判定容差。平方距離請先轉回距離再比較。
EPS = 1e-7
# 僅輸出 floor 的捨入誤差保護；不是幾何等距或交點判定容差。
FLOOR_EPS = 1e-9
CANVAS_SIZE = 600.0


def add(a: Point, b: Point) -> Point:
    return a[0] + b[0], a[1] + b[1]


def sub(a: Point, b: Point) -> Point:
    return a[0] - b[0], a[1] - b[1]


def scale(a: Point, factor: float) -> Point:
    return a[0] * factor, a[1] * factor


def dot(a: Point, b: Point) -> float:
    return a[0] * b[0] + a[1] * b[1]


def cross(a: Point, b: Point) -> float:
    return a[0] * b[1] - a[1] * b[0]


def distance(a: Point, b: Point) -> float:
    return hypot(*sub(a, b))


def normalize(vector: Point) -> Point:
    length = hypot(*vector)
    if not isfinite(length) or length == 0.0:
        raise ValueError("方向必須為非零有限向量")
    return vector[0] / length, vector[1] / length


def point_at(m: Point, u: Point, t: float) -> Point:
    """僅對有限 t 求點，避免 inf * 0 產生 NaN。"""
    if not isfinite(t):
        raise ValueError("無限參數不具有有限端點")
    return add(m, scale(u, t))


def parameter_of(point: Point, m: Point, u: Point) -> float:
    """點在直線上的投影參數；u 不必是單位向量。"""
    length_squared = dot(u, u)
    if length_squared == 0.0:
        raise ValueError("方向不可為零")
    return dot(sub(point, m), u) / length_squared


def bisector(
    points: Sequence[Point], site_a: int, site_b: int,
    t0: float = -inf, t1: float = inf,
) -> Edge:
    """依 F2 建立 canonical Edge；區間一律沿 canonical u 解讀。

    points 必須為全域 sorted unique 表。可傳反序 index，但 t0/t1 仍是
    canonical 方向的參數，不會隨呼叫順序翻轉。重複座標應由前處理去除。
    """
    if not (0 <= site_a < len(points) and 0 <= site_b < len(points)):
        raise ValueError("site index 超出點表範圍")
    site_a, site_b = sorted((site_a, site_b))
    if site_a == site_b or points[site_a] >= points[site_b]:
        raise ValueError("需兩個不同且符合 lexical index 順序的 site")
    if not t0 <= t1 or t0 == inf or t1 == -inf:
        raise ValueError("無效的 edge 參數區間")
    a, b = points[site_a], points[site_b]
    d = sub(b, a)
    m = scale(add(a, b), 0.5)
    u = normalize((-d[1], d[0]))
    return Edge(site_a, site_b, m, u, t0, t1)


def line_intersection(m: Point, u: Point, n: Point, v: Point) -> tuple[float, float] | None:
    """求 m+t*u = n+s*v 的 (t,s)；平行／重合回傳 None。

    平行測試以兩方向長度正規化，避免向量尺度影響 EPS 語意。
    不在此截斷參數區間，供 merge 分別判斷前進方向與 candidate 範圍。
    """
    magnitude = hypot(*u) * hypot(*v)
    if magnitude == 0.0 or not isfinite(magnitude):
        raise ValueError("交點方向必須非零且有限")
    denominator = cross(u, v)
    if abs(denominator) <= EPS * magnitude:
        return None
    offset = sub(n, m)
    return cross(offset, v) / denominator, cross(offset, u) / denominator


def in_interval(t: float, t0: float, t1: float) -> bool:
    return t0 - EPS <= t <= t1 + EPS
