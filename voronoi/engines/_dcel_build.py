# Copyright (c) 2026 NitanCos
# NSYSU Design and Analysis of Algorithms — Term Project: Voronoi Diagram (Divide-and-Conquer)

"""dcel engine 的遞迴、快照與 Stats（規格 v1.2 §3、§9.5、§12）。

- 遞迴與 baseline 相同：去重 lexical 排序一次、[lo, hi) 以 mid=(lo+hi)//2 對半、只有單點 base case；
  每次 merge 前 yield BeforeMerge（D-02），merge 後 yield AfterMerge。每個 generator 一份 `_Builder`。
- 快照：本子問題 edge 清單 = 左 child 清單 + 右 child 清單（濾掉 dead）+ HP；以兩輪穩定 counting sort
  （先 site_b、再 site_a，bucket 只開 [lo, hi)）得到與 baseline 相同的 (site_a, site_b) 順序。
- 公開轉接逐式沿用 baseline：L=hypot(w)、u=w/L、t=(N/D)*L（`baseline._scaled`）；HP 先轉接（S-02）。
- 診斷訊息沿用 `baseline._Context`（只讀取使用）；它讀 `builder.pts` 與 `edge.describe(points)`。
"""

from dataclasses import dataclass, fields
from math import hypot, inf

from voronoi.engines._dcel_merge import _Merge
from voronoi.engines._dcel_struct import _Cell, _DEdge
from voronoi.engines._dcel_surgery import collinear_merge
from voronoi.engines.baseline import HP_STAGE, SNAPSHOT_STAGE, _Context, _scaled
from voronoi.exact import IntPoint
from voronoi.hull import bridges, convex_hull
from voronoi.model import AfterMerge, BeforeMerge, Edge, SplitPosition, VoronoiDiagram, VoronoiResult


@dataclass(frozen=True, slots=True)
class MergeStats:
    """每次 merge 一筆（規格 §12.2）；validate=False 時 validation_searches 為 0。"""

    size: int
    child_edges: int
    events: int
    edges_examined: int
    certified: int
    terminal_certified: int
    a02_deleted: int
    hits: int
    tie_rotation_steps: int
    tie_bridge_points: int
    dead_link_steps: int
    gap_locate_steps: int
    hit_neighbor_checks: int
    port_checks: int
    port_links: int
    validation_searches: int


STAT_FIELDS = tuple(f.name for f in fields(MergeStats))


class _Counter:
    """merge 期間累計的可變計數器；結束時凍結成 MergeStats。"""

    __slots__ = STAT_FIELDS

    def __init__(self, size: int, child_edges: int) -> None:
        for name in STAT_FIELDS:
            setattr(self, name, 0)
        self.size, self.child_edges = size, child_edges

    def freeze(self) -> MergeStats:
        return MergeStats(**{name: getattr(self, name) for name in STAT_FIELDS})


class _Builder:
    """單次建構的私有精確狀態；每個 generator 各有一份，不共享。"""

    def __init__(self, ints: tuple[IntPoint, ...], validate: bool, stats) -> None:
        self.pts = ints
        self.public_points = tuple((float(x), float(y)) for x, y in ints)
        self.cells = [_Cell(i) for i in range(len(ints))]
        self.validate = validate
        self.stats = stats
        self.port_serial = 0  # 每個有限事件一個身份標記（手術的 ports 候選去重，不用 dict）

    def new_edge(self, a: int, b: int, lo, hi, lo_witness=None, hi_witness=None) -> _DEdge:
        return _DEdge(a, b, lo, hi, lo_witness, hi_witness, self.cells[a], self.cells[b])

    # ------------------------------------------------------------------ 公開轉接與快照

    def public(self, edge: _DEdge, context: _Context, stage: str) -> Edge:
        """與 baseline `_Builder._public` 逐式相同；轉接失敗附 merge context 與階段（S-02）。"""
        if edge.public is None:
            (xa, ya), (xb, yb) = self.pts[edge.a], self.pts[edge.b]
            wx, wy = -(yb - ya), xb - xa
            length = hypot(wx, wy)
            t0, t1 = _scaled(edge.lo, length), _scaled(edge.hi, length)
            if t0 != t0 or t1 != t1 or not t0 < t1 or t0 == inf or t1 == -inf:
                raise context.stage_error(stage, f"公開轉接結果非有限或破壞區間次序：t=[{t0!r}, {t1!r}]", edge)
            edge.public = Edge(edge.a, edge.b, ((xa + xb) / 2, (ya + yb) / 2), (wx / length, wy / length), t0, t1)
        return edge.public

    def snapshot(self, lo: int, hi: int, edges, hull, context: _Context) -> VoronoiDiagram:
        publics = [self.public(e, context, SNAPSHOT_STAGE) for e in edges]
        for attribute in ("site_b", "site_a"):  # LSD：先次要鍵、再主要鍵；兩輪皆穩定
            buckets: list[list[Edge]] = [[] for _ in range(hi - lo)]
            for e in publics:
                buckets[getattr(e, attribute) - lo].append(e)
            publics = [e for bucket in buckets for e in bucket]
        return VoronoiDiagram(self.public_points, tuple(range(lo, hi)), tuple(publics), hull)

    # ------------------------------------------------------------------ D&C

    def solve(self, lo: int, hi: int, depth: int):
        """回傳 (快照, 本子問題的存活 edge 清單)；單點為 base case。"""
        if hi - lo == 1:
            return VoronoiDiagram(self.public_points, (lo,), (), (lo,)), []
        mid = (lo + hi) // 2
        left, left_edges = yield from self.solve(lo, mid, depth + 1)
        right, right_edges = yield from self.solve(mid, hi, depth + 1)
        # D-02：merge 計算之前暫停。
        yield BeforeMerge(depth, left, right, SplitPosition(mid - 1, mid))
        hull, edges, hp_edges, context = self.merge(lo, mid, hi, left_edges, right_edges)
        hp = tuple(self.public(e, context, HP_STAGE) for e in hp_edges)
        diagram = self.snapshot(lo, hi, edges, hull, context)
        yield AfterMerge(depth, hp, diagram)
        return diagram, edges

    def merge(self, lo: int, mid: int, hi: int, left_edges: list, right_edges: list):
        pts = self.pts
        hull = convex_hull(pts, range(lo, hi))
        upper, lower = bridges(pts, range(lo, mid), range(mid, hi), hull)
        context = _Context(self, lo, mid, hi, upper, lower)
        counter = _Counter(hi - lo, len(left_edges) + len(right_edges))
        if upper == lower:
            # 全共線：HP 為 bridge pair 的一條完整直線，不掃描、不刪除（§9.4.4）。
            hp_edges = [collinear_merge(self, context, upper, counter)]
            edges = left_edges + right_edges + hp_edges
            if self.validate:
                from voronoi.engines._dcel_validate import check_structure

                check_structure(self, context, edges, range(lo, hi), collinear=True)
        else:
            hp_edges = _Merge(self, context, lo, mid, hi, left_edges, right_edges, counter).run()
            edges = [e for e in left_edges if not e.dead] + [e for e in right_edges if not e.dead] + hp_edges
        if self.stats is not None:
            self.stats.append(counter.freeze())
        return hull, edges, hp_edges, context


def run(points, validate: bool, stats):
    """建構入口（給 dcel.py）：驗證值域、去重排序一次，回傳 generator（return VoronoiResult）。"""
    from voronoi.engines.baseline import _validate

    points = list(points)
    ints = _validate(points)
    original = tuple(tuple(p) for p in points)
    return _run(original, tuple(sorted(set(ints))), validate, stats)


def _run(original: tuple, unique: tuple[IntPoint, ...], validate: bool, stats):
    builder = _Builder(unique, validate, stats)
    if not unique:
        return VoronoiResult(original, VoronoiDiagram((), (), (), ()))
    diagram, _ = yield from builder.solve(0, len(unique), 0)
    return VoronoiResult(original, diagram)
