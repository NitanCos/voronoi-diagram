# Copyright (c) 2026 NitanCos
# NSYSU Design and Analysis of Algorithms — Term Project: Voronoi Diagram (Divide-and-Conquer)

"""Convex hull 與 bridge（原規格 4.4、AMENDMENTS A-05）；全部以整數 orient 精確判定。

Hull 以全域 site index tuple 表示：不重複起點，從 lexical 最小點出發沿正 cross
方向（y 向下畫面為順時針）；去除共線中間點；單點為 (i,)，全共線且至少兩點為
lexical 兩端點，空集合為 ()。Phase 1 每次 merge 以 Andrew monotone chain 重算。
"""

from collections.abc import Sequence

from voronoi.exact import IntPoint, orient


def convex_hull(points: Sequence[IntPoint], site_ids: Sequence[int]) -> tuple[int, ...]:
    """site_ids 須為 lexical 遞增（全域 index 已依 lexical 排序）。"""
    ids = list(site_ids)
    if len(ids) <= 2:
        return tuple(ids)
    lower: list[int] = []
    for i in ids:
        while len(lower) >= 2 and orient(points[lower[-2]], points[lower[-1]], points[i]) <= 0:
            lower.pop()
        lower.append(i)
    upper: list[int] = []
    for i in reversed(ids):
        while len(upper) >= 2 and orient(points[upper[-2]], points[upper[-1]], points[i]) <= 0:
            upper.pop()
        upper.append(i)
    chain = lower[:-1] + upper[:-1]
    if len(chain) == 2 and chain[0] == chain[1]:
        return (chain[0],)
    return tuple(chain)


def _closest_pair_on_line(
    points: Sequence[IntPoint],
    left_ids: Sequence[int],
    right_ids: Sequence[int],
    p: int,
    q: int,
) -> tuple[int, int]:
    """直線 pq 上，S_L 最靠近 S_R 與 S_R 最靠近 S_L 的點（4.4 共線修正）。

    S_L 是 lexical 前綴，沿任一直線 lexical 次序單調，故左側取線上 lexical 最大、
    右側取線上 lexical 最小；使用子問題完整 site 集合，不只看 hull 端點（A-05）。
    """
    a, b = points[p], points[q]
    best_left = max((i for i in left_ids if orient(a, b, points[i]) == 0), key=lambda i: points[i])
    best_right = min((i for i in right_ids if orient(a, b, points[i]) == 0), key=lambda i: points[i])
    return best_left, best_right


def bridges(
    points: Sequence[IntPoint],
    left_ids: Sequence[int],
    right_ids: Sequence[int],
    hull: Sequence[int],
) -> tuple[tuple[int, int], tuple[int, int]]:
    """回傳 (upper, lower)，皆為 (S_L site, S_R site)。

    Upper (Pa, Pb)：所有 q 使 cross(Pb−Pa, q−Pa) ≥ 0；lower (Pc, Pd)：cross(Pd−Pc, q−Pc) ≤ 0。
    hull 依正 cross 方向排列時其餘點皆在每條 hull 邊的 cross ≥ 0 側，故由左到右的
    hull 邊是 upper bridge、由右到左的是 lower bridge。全共線時兩者相同。
    """
    left = set(left_ids)
    if len(hull) == 2:
        pair = _closest_pair_on_line(points, left_ids, right_ids, hull[0], hull[1])
        return pair, pair
    upper = lower = None
    for k, p in enumerate(hull):
        q = hull[(k + 1) % len(hull)]
        if p in left and q not in left:
            upper = _closest_pair_on_line(points, left_ids, right_ids, p, q)
        elif p not in left and q in left:
            lower = _closest_pair_on_line(points, left_ids, right_ids, q, p)
    if upper is None or lower is None:
        raise ValueError(f"hull {tuple(hull)} 沒有跨左右的邊；左右子集合不是 lexical 分割")
    return upper, lower
