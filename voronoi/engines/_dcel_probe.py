# Copyright (c) 2026 NitanCos
# NSYSU Design and Analysis of Algorithms — Term Project: Voronoi Diagram (Divide-and-Conquer)

"""dcel 白箱測試的探針（Phase 2C 撰寫、不凍結；契約見 tests/phase2/test_dcel_whitebox.py 開頭）。

- `ring(k)`：以 dcel 實際使用的 `_Half`／`_DEdge`／`_Cell` 與 `kill`／`live_next` 建立一個 cell 的 live ring；
  `r.impl` 為這 k 條 `_Half`。
- `strip_entry_gap(...)`：直接呼叫 dcel 初始化帶狀 cell 時使用的 `strip_entry_direction`。
- `MUTATIONS`／`construct_mutated(...)`：故障注入只在本模組以 monkeypatch 或包裝實作，dcel 本體沒有任何開關。
- `capture_topology()`（Phase 2D-1，唯讀）：包裝 `_Builder.merge`，在每次 merge 結束、上一層讀取之前記錄該次子問題
  [lo, hi) 的存活 half-edge 拓撲；離開時還原。不改變任何狀態，也不影響上面三個凍結介面。

測試以外的程式不得 import 本模組。
"""

from contextlib import contextmanager

from voronoi.engines import _dcel_merge as M
from voronoi.engines import _dcel_struct as S
from voronoi.engines import _dcel_validate as V
from voronoi.exact import NEG_INF, POS_INF

MUTATIONS = frozenset({
    "omit_vertex_twins",
    "shadow_keeps_a02",
    "self_loop_as_empty",
    "advance_edge_entry_cursor",
})


class _Ring:
    """薄包裝：編號 0..k−1 對應 `impl` 中的 dcel `_Half`；操作全部轉給 dcel 的函式。"""

    def __init__(self, halves: list) -> None:
        self.impl = halves
        self._index = {id(h): i for i, h in enumerate(halves)}

    def _of(self, h):
        return None if h is None else self._index[id(h)]

    def kill(self, i: int) -> None:
        S.kill(self.impl[i].edge)

    def live_next(self, i: int):
        return self._of(S.live_next(self.impl[i]))

    @property
    def live_count(self) -> int:
        return self.impl[0].cell.live_count

    def links(self) -> tuple[tuple[int, ...], tuple[int, ...]]:
        return (
            tuple(self._index[id(h.next)] for h in self.impl),
            tuple(self._index[id(h.prev)] for h in self.impl),
        )


def ring(k: int) -> _Ring:
    """一個 cell（owner 0）的 k 條 half-edge；每條 edge 的另一條 half-edge 各自放在暫存 cell。"""
    cell = S._Cell(0)
    halves = []
    for i in range(k):
        edge = S._DEdge(0, i + 1, NEG_INF, POS_INF, None, None, cell, S._Cell(i + 1))
        halves.append(edge.h_a)
    for i, h in enumerate(halves):
        h.next = halves[(i + 1) % k]
        h.prev = halves[(i - 1) % k]
    twins = [h.twin for h in halves]
    S.begin_ring(halves + twins)
    return _Ring(halves)


def strip_entry_gap(points, px, py, owner, neighbors):
    return S.strip_entry_direction(points, px, py, owner, tuple(neighbors))


@contextmanager
def _mutation(name: str):
    """以 monkeypatch 替換 dcel 的一個接縫；離開時一律還原。"""
    if name not in MUTATIONS:
        raise KeyError(name)
    saved = []

    def patch(owner, attribute, value):
        saved.append((owner, attribute, getattr(owner, attribute)))
        setattr(owner, attribute, value)

    if name == "omit_vertex_twins":
        # 頂點事件的 ports 候選只收旋轉得到的 outgoing，不收 twin。
        patch(M._Merge, "vertex_port_candidates", lambda self, rotation: list(rotation))
    elif name == "shadow_keeps_a02":
        # 影子不排除、也不記錄 A-02 dead 的 edge。
        patch(V._Shadow, "record_a02", lambda self, edge: None)
    elif name == "self_loop_as_empty":
        # 只剩一條活 half-edge 時當成空 cell（live_next／live_prev 回傳 None，游標為 None）。
        patch(S, "ring_is_empty", lambda cell: cell.live_count <= 1)
    elif name == "advance_edge_entry_cursor":
        # edge 入口時游標多推一格：live_next(live_next(h′))（右側 live_prev）。
        original = M._Merge.edge_entry_cursor

        def advanced(self, anchor, side):
            first = original(self, anchor, side)
            return None if first is None else original(self, first, side)

        patch(M._Merge, "edge_entry_cursor", advanced)
    try:
        yield
    finally:
        for owner, attribute, value in reversed(saved):
            setattr(owner, attribute, value)


def construct_mutated(points, name, *, validate=True):
    """與 dcel.construct 相同，但套用指定的故障注入；結束後還原。"""
    from voronoi.engines import dcel

    with _mutation(name):
        return dcel.construct(points, validate=validate)


# ---------------------------------------------------------------- 唯讀拓撲觀察（Phase 2D-1）

def _half_key(h) -> tuple[int, int]:
    """half-edge 以 (owner, 另一個 owner) 識別；同一 site pair 在一個 diagram 中只有一條 edge。"""
    return h.owner, h.twin.owner


def _topology_record(builder, lo: int, hi: int, edges) -> dict:
    halves = {}
    for edge in edges:
        for h in (edge.h_a, edge.h_b):
            halves[_half_key(h)] = {
                "next": _half_key(h.next),
                "prev": _half_key(h.prev),
                "twin": _half_key(h.twin),
                "twin_same_edge": h.twin.edge is edge,
                "refs_dead": any(x.edge.dead for x in (h.next, h.prev, h.twin)),
            }
    gaps = {}
    for site in range(lo, hi):
        cell = builder.cells[site]
        gaps[site] = (
            tuple(sorted(_half_key(h) for h in cell.gap_out)),
            tuple(sorted(_half_key(h) for h in cell.gap_in)),
            any(h.edge.dead for h in cell.gap_out + cell.gap_in),
        )
    return {
        "lo": lo,
        "hi": hi,
        "edges": {(e.a, e.b): (e.lo, e.hi) for e in edges},
        "halves": halves,
        "gaps": gaps,
    }


@contextmanager
def capture_topology():
    """每次 merge 結束後（上一層讀取之前）記錄 [lo, hi) 的存活 half-edge 拓撲；yield 記錄清單，離開時還原。"""
    from voronoi.engines import _dcel_build as B

    records: list[dict] = []
    original = B._Builder.merge

    def recording(self, lo, mid, hi, left_edges, right_edges):
        result = original(self, lo, mid, hi, left_edges, right_edges)
        records.append(_topology_record(self, lo, hi, result[1]))
        return result

    B._Builder.merge = recording
    try:
        yield records
    finally:
        B._Builder.merge = original
