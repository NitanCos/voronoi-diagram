# Copyright (c) 2026 NitanCos
# NSYSU Design and Analysis of Algorithms — Term Project: Voronoi Diagram (Divide-and-Conquer)

"""由公開事件與精確參考解分析每次 merge：HP 事件點、owner 改變、child 頂點、等距 site。

只讀公開快照（BeforeMerge／AfterMerge）與 tests/support/exact_vd 的 Fraction 計算，
不讀任何 engine 的私有狀態；用來確認具名 fixture 確實具備宣稱的構型。
"""

from collections.abc import Sequence
from dataclasses import dataclass
from fractions import Fraction
from itertools import combinations

from tests.support.exact_vd import (
    circumcenter,
    exact_edges,
    exact_vertices,
    sorted_unique,
    squared_distance,
)
from voronoi.model import AfterMerge, BeforeMerge, Edge

type IntPoint = tuple[int, int]


@dataclass(frozen=True)
class Merge:
    before: BeforeMerge
    after: AfterMerge

    @property
    def depth(self) -> int:
        return self.after.depth

    @property
    def left_ids(self) -> tuple[int, ...]:
        return self.before.left.site_ids

    @property
    def right_ids(self) -> tuple[int, ...]:
        return self.before.right.site_ids


@dataclass(frozen=True)
class HPEvent:
    index: int  # 第 index 段與第 index+1 段之間的事件
    q: tuple[Fraction, Fraction]
    old: tuple[int, int]
    new: tuple[int, int]

    @property
    def left_changed(self) -> bool:
        return self.old[0] != self.new[0]

    @property
    def right_changed(self) -> bool:
        return self.old[1] != self.new[1]


def run_merges(engine, points: Sequence) -> tuple[tuple[IntPoint, ...], list[Merge]]:
    """回傳 (sorted unique 整數點, 依後序排列的 merge 清單)。"""
    pts = sorted_unique(points)
    merges: list[Merge] = []
    pending: BeforeMerge | None = None
    for event in engine.iter_construct(list(points)):
        if isinstance(event, BeforeMerge):
            pending = event
        else:
            merges.append(Merge(pending, event))
    return pts, merges


def root(engine, points: Sequence) -> tuple[tuple[IntPoint, ...], Merge]:
    pts, merges = run_merges(engine, points)
    return pts, merges[-1]


def hp_events(pts: Sequence[IntPoint], hp: Sequence[Edge]) -> list[HPEvent]:
    """相鄰 HP 片段之間的事件；事件點為涉及 site 的精確外心。"""
    events = []
    for i in range(len(hp) - 1):
        old = (hp[i].site_a, hp[i].site_b)
        new = (hp[i + 1].site_a, hp[i + 1].site_b)
        q = None
        for a, b, c in combinations(sorted(set(old) | set(new)), 3):
            q = circumcenter(pts[a], pts[b], pts[c])
            if q is not None:
                break
        if q is None:
            raise AssertionError(f"HP 第 {i} 個事件找不到非共線 triple：{old}→{new}")
        events.append(HPEvent(i, q, old, new))
    return events


def child_vertices(pts: Sequence[IntPoint], ids: Sequence[int]) -> set[tuple[Fraction, Fraction]]:
    if len(ids) < 3:
        return set()
    return exact_vertices(pts, exact_edges(pts, ids).values())


def equidistant(pts: Sequence[IntPoint], q, ids: Sequence[int], reference: int) -> list[int]:
    """ids 中與 q 的距離等於 reference site 的 site。"""
    d = squared_distance(q, pts[reference])
    return [i for i in ids if squared_distance(q, pts[i]) == d]


def vertex_entries(pts: Sequence[IntPoint], merge: Merge) -> list[tuple[str, int]]:
    """(側, 事件編號)：事件點恰為該側 child 的精確頂點，且該側 owner 在此事件改變。"""
    left_v = child_vertices(pts, merge.left_ids)
    right_v = child_vertices(pts, merge.right_ids)
    found = []
    for event in hp_events(pts, merge.after.hp):
        if event.left_changed and event.q in left_v:
            found.append(("left", event.index))
        if event.right_changed and event.q in right_v:
            found.append(("right", event.index))
    return found


def owner_reentry(hp: Sequence[Edge], side: int) -> bool:
    """該側 owner 是否在不連續的 HP 片段再次出現（cell 重入）。"""
    owners = [(e.site_a, e.site_b)[side] for e in hp]
    runs = [o for i, o in enumerate(owners) if i == 0 or owners[i - 1] != o]
    return len(runs) != len(set(runs))


def pair_direction(pts: Sequence[IntPoint], a: int, b: int) -> IntPoint:
    """F2 的整數方向 w = J(b−a)。"""
    return (-(pts[b][1] - pts[a][1]), pts[b][0] - pts[a][0])


def parallel(u: IntPoint, v: IntPoint) -> bool:
    return u[0] * v[1] - u[1] * v[0] == 0


def collinear(pts: Sequence[IntPoint], ids: Sequence[int]) -> bool:
    if len(ids) < 3:
        return True
    a, b = pts[ids[0]], pts[ids[1]]
    return all((b[0] - a[0]) * (pts[i][1] - a[1]) - (b[1] - a[1]) * (pts[i][0] - a[0]) == 0 for i in ids[2:])


def incident(edges: Sequence[Edge], site: int) -> list[Edge]:
    return [e for e in edges if site in (e.site_a, e.site_b)]


def is_full_line(edge: Edge) -> bool:
    return edge.t0 == float("-inf") and edge.t1 == float("inf")


def is_unbounded(edge: Edge) -> bool:
    return edge.t0 == float("-inf") or edge.t1 == float("inf")
