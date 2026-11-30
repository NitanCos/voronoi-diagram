# Copyright (c) 2026 NitanCos
# NSYSU Design and Analysis of Algorithms — Term Project: Voronoi Diagram (Divide-and-Conquer)

"""data/phase2 具名 fixture 的自我檢查（現在就以 baseline 執行）。

1. 格式：每組有用途與來源、id 不重複、規格 v1.2 §13.1 的名稱都有對應（output-exact-grouping 留到 2D）。
2. 構型：以 baseline 的公開事件加精確參考解（tests/support/exact_vd），確認每組確實具備宣稱的構型，
   例如 vertex-entry 的事件點真的是 child 頂點且 owner 真的改變。公開事件分辨不出的性質
   （A-02 與 F1(b) 的區別、ports、live ring）在註解中寫明，由 2C 的驗證模式與白箱測試覆蓋；
   只有 shadow-excludes-a02-only 的「根 merge 有 A-02 刪除」以包裝 baseline 私有 `_truncate` 觀察（不修改 baseline）。
"""

from fractions import Fraction
from math import hypot

import pytest

from tests.phase2.analysis import (
    child_vertices,
    collinear,
    equidistant,
    hp_events,
    incident,
    is_full_line,
    is_unbounded,
    owner_reentry,
    pair_direction,
    parallel,
    root,
    run_merges,
    vertex_entries,
)
from tests.phase2.fixtures import (
    ASTRA_FLOAT_TRIPLE,
    HIGH_DEGREE_STORED,
    NAMED_FILE,
    PHASE2,
    high_degree_points,
    named,
    render_named_high_degree,
)
from voronoi.engines import baseline
from voronoi.exact import event_key

FIX = named()


def points(case_id: str):
    return FIX[case_id].points


def index_of(pts, point) -> int:
    return pts.index(point)


# ---------------------------------------------------------------- 格式與涵蓋範圍

SPEC_13_1 = {
    "parallel-entry-retained-ray": ["parallel-entry-retained-ray"],
    "cell-reentry-two-cuts": ["cell-reentry-two-cuts"],
    "high-order-circle": ["high-order-circle"],
    "same-side-tie": ["same-side-tie"],
    "semistrip-one-gap": ["semistrip-one-gap"],
    "collinear-strip": [
        "collinear-strip-three", "collinear-strip-six", "collinear-strip-left-child",
        "collinear-strip-right-child", "collinear-strip-parallel-children",
    ],
    "same-coordinate-different-child-vertex": ["same-coordinate-different-child-vertex"],
    "multi-port-rebuild": ["multi-port-rebuild-left", "multi-port-rebuild-right", "multi-port-rebuild-both"],
    "vertex-entry": [
        "vertex-entry-right", "vertex-entry-left", "vertex-entry-left-then-right",
        "vertex-entry-both-sides-same-event",
    ],
    "public-float-order": ["public-float-order"],
    "high-degree-paused-owner": [f"high-degree-paused-owner-k{k}" for k in HIGH_DEGREE_STORED],
    "fi-live-self-loop-entry": ["fi-live-self-loop-entry"],
    "vertex-star-all-owner-ports": ["vertex-star-all-owner-ports"],
    "shadow-excludes-a02-only": ["shadow-excludes-a02-only"],
    "gap-boundary-directions": [
        "gap-boundary-parallel-edge", "gap-boundary-parallel-rays", "gap-boundary-halfplane-child",
        "gap-boundary-semistrip-vertical",
    ],
}
EXTRA = ["edge-entry-next-live-edge"]  # 白箱故障注入 advance_edge_entry_cursor 用（§6.5 edge 入口）


def test_every_spec_name_has_cases_and_no_unlisted_case():
    listed = [cid for ids in SPEC_13_1.values() for cid in ids] + EXTRA
    assert sorted(listed) == sorted(FIX), "named.in 與 §13.1 對照表不一致"
    assert len(SPEC_13_1["vertex-entry"]) >= 3


@pytest.mark.parametrize("case_id", sorted(FIX))
def test_case_has_purpose_and_source(case_id):
    notes = FIX[case_id].notes
    assert any(n.startswith("用途：") for n in notes), case_id
    assert any(n.startswith("來源：") for n in notes), case_id
    assert all(0 <= c <= 600 for p in FIX[case_id].points for c in p)


def test_file_ends_with_stop_marker():
    text = (PHASE2 / NAMED_FILE).read_text(encoding="utf-8")
    assert text.endswith("\n0\n")


@pytest.mark.parametrize("k", HIGH_DEGREE_STORED)
def test_stored_high_degree_cases_are_reproducible(k):
    text = (PHASE2 / NAMED_FILE).read_text(encoding="utf-8")
    assert render_named_high_degree(k) in text
    assert FIX[f"high-degree-paused-owner-k{k}"].points == high_degree_points(k)


# ---------------------------------------------------------------- 構型確認

def test_parallel_entry_retained_ray():
    for case_id in ("parallel-entry-retained-ray", "gap-boundary-parallel-edge"):
        pts, merge = root(baseline, points(case_id))
        a, b = index_of(pts, (100, 100)), index_of(pts, (200, 100))
        child = [e for e in merge.before.left.edges if (e.site_a, e.site_b) == (a, b)]
        assert len(child) == 1 and is_full_line(child[0]), "左 child 的 x=150 應為完整直線"
        first = merge.after.hp[0]
        assert parallel(pair_direction(pts, a, b), pair_direction(pts, first.site_a, first.site_b))
        final = [e for e in merge.after.diagram.edges if (e.site_a, e.site_b) == (a, b)]
        assert len(final) == 1 and final[0].t0 == float("-inf") and abs(final[0].t1 - 150.0) < 1e-9


@pytest.mark.parametrize("case_id", ["cell-reentry-two-cuts", "fi-live-self-loop-entry"])
def test_r02b_self_loop_entry_and_two_cuts(case_id):
    pts, merge = root(baseline, points(case_id))
    events = hp_events(pts, merge.after.hp)
    assert events[0].q == (Fraction(150), Fraction(50))
    assert (events[0].old, events[0].new) == ((0, 2), (1, 2))
    assert owner_reentry(merge.after.hp, 0)
    # 同一條 child edge (0,1) 被截斷兩次：最終 x=150、y∈[50,350]（t=s·|w|，|w|=100）。
    final = [e for e in merge.after.diagram.edges if (e.site_a, e.site_b) == (0, 1)]
    assert len(final) == 1 and abs(final[0].t0 + 150.0) < 1e-9 and abs(final[0].t1 - 150.0) < 1e-9
    # 入口時新 left cell（owner 1）在左 child 只有這一條 edge（自環）。
    assert len(incident(merge.before.left.edges, 1)) == 1


@pytest.mark.parametrize(
    "case_id", ["high-order-circle", "vertex-star-all-owner-ports", "vertex-entry-both-sides-same-event"]
)
def test_twelve_point_circle_event(case_id):
    pts, merge = root(baseline, points(case_id))
    center = (Fraction(300), Fraction(300))
    events = [e for e in hp_events(pts, merge.after.hp) if e.q == center]
    assert len(events) == 1
    event = events[0]
    ties = equidistant(pts, center, merge.left_ids + merge.right_ids, event.old[0])
    assert len(ties) == 12
    middle = set(ties) - set(event.old) - set(event.new)
    assert len(middle) == 8, "扣掉舊／新 SG 後應有 8 個中間 owner"
    sides = {side for side, index in vertex_entries(pts, merge) if index == event.index}
    assert sides == {"left", "right"}, "同一事件兩側都是 child 頂點入口"


@pytest.mark.parametrize("case_id", ["same-side-tie", "shadow-excludes-a02-only"])
def test_same_side_tie(case_id):
    pts, merge = root(baseline, points(case_id))
    center = (Fraction(300), Fraction(300))
    events = [e for e in hp_events(pts, merge.after.hp) if e.q == center]
    assert len(events) == 1
    assert len(equidistant(pts, center, merge.left_ids, events[0].old[0])) >= 3, "左側至少 3 個 tie"
    assert ("left", events[0].index) in vertex_entries(pts, merge)


def test_shadow_case_has_a02_deletion_in_root_merge(monkeypatch):
    """包裝 baseline 私有 `_truncate`（不修改檔案）：根 merge 中有命中 edge 被 A-02 截成空或單點而刪除。"""
    deleted = []
    original = baseline._Builder._truncate

    def recording(self, context, eid, edge, z, sg, best, notes):
        original(self, context, eid, edge, z, sg, best, notes)
        if eid not in self.edges:
            deleted.append((context.lo, context.hi, edge.a, edge.b))

    monkeypatch.setattr(baseline._Builder, "_truncate", recording)
    pts = points("shadow-excludes-a02-only")
    baseline.construct(list(pts))
    assert any(lo == 0 and hi == len(pts) for lo, hi, _, _ in deleted), deleted


@pytest.mark.parametrize("case_id", ["semistrip-one-gap", "gap-boundary-semistrip-vertical"])
def test_semistrip_site_has_two_parallel_rays_and_is_not_hull_vertex(case_id):
    target = (100, 0) if case_id == "semistrip-one-gap" else (0, 100)
    pts, merge = root(baseline, points(case_id))
    site = index_of(pts, target)
    diagram = merge.after.diagram
    assert site not in diagram.hull
    rays = [e for e in incident(diagram.edges, site) if is_unbounded(e)]
    assert len(rays) == 2
    assert parallel(pair_direction(pts, rays[0].site_a, rays[0].site_b),
                    pair_direction(pts, rays[1].site_a, rays[1].site_b))


def _strip_middle(pts, diagram, ids):
    middle = sorted(ids, key=lambda i: pts[i])[1:-1]
    return all(sum(is_full_line(e) for e in incident(diagram.edges, i)) == 2 for i in middle)


@pytest.mark.parametrize("case_id", ["collinear-strip-three", "collinear-strip-six"])
def test_all_collinear_merges_are_single_full_lines(case_id):
    pts, merges = run_merges(baseline, points(case_id))
    assert collinear(pts, range(len(pts)))
    for merge in merges:
        assert len(merge.after.hp) == 1 and is_full_line(merge.after.hp[0])
    assert _strip_middle(pts, merges[-1].after.diagram, range(len(pts)))


@pytest.mark.parametrize(
    "case_id, collinear_side",
    [
        ("collinear-strip-left-child", "left"),
        ("collinear-strip-right-child", "right"),
        ("collinear-strip-parallel-children", "both"),
    ],
)
def test_collinear_child_merges(case_id, collinear_side):
    pts, merge = root(baseline, points(case_id))
    sides = {"left": (merge.left_ids, merge.before.left), "right": (merge.right_ids, merge.before.right)}
    for side, (ids, diagram) in sides.items():
        expected = collinear_side in (side, "both")
        assert collinear(pts, ids) == expected, side
        if expected:
            assert _strip_middle(pts, diagram, ids), f"{side} child 的中間 site 應為帶狀 cell"
    if collinear_side == "both":
        lines = [pair_direction(pts, ids[0], ids[1]) for ids in (merge.left_ids, merge.right_ids)]
        assert parallel(*lines), "兩個 child 的直線應互相平行"


def test_same_coordinate_different_child_vertex():
    pts, merge = root(baseline, points("same-coordinate-different-child-vertex"))
    shared = child_vertices(pts, merge.left_ids) & child_vertices(pts, merge.right_ids)
    assert shared, "左右 child 應有座標精確相同的頂點"


@pytest.mark.parametrize(
    "case_id, sides",
    [
        ("multi-port-rebuild-left", {0}),
        ("multi-port-rebuild-right", {1}),
        ("multi-port-rebuild-both", {0, 1}),
    ],
)
def test_multi_port_rebuild(case_id, sides):
    pts, merge = root(baseline, points(case_id))
    hp = merge.after.hp
    assert {s for s in (0, 1) if owner_reentry(hp, s)} == sides
    both = [e for e in hp_events(pts, hp)
            if e.left_changed and e.right_changed and len(set(e.old) | set(e.new)) == 4]
    assert both, "應有一個事件兩側同時換 owner"


VERTEX_ENTRY = {
    "vertex-entry-right": {"right"},
    "vertex-entry-left": {"left"},
    "vertex-entry-left-then-right": {"left", "right"},
    "vertex-entry-both-sides-same-event": {"left", "right"},
}


@pytest.mark.parametrize("case_id", sorted(VERTEX_ENTRY))
def test_vertex_entry_is_child_vertex_with_owner_change(case_id):
    pts, merge = root(baseline, points(case_id))
    found = vertex_entries(pts, merge)
    assert {side for side, _ in found} == VERTEX_ENTRY[case_id], found
    if case_id == "vertex-entry-left-then-right":
        left = min(i for s, i in found if s == "left")
        right = max(i for s, i in found if s == "right")
        assert left < right, "左側頂點入口應早於右側（不同事件）"


def test_vertex_entry_group_covers_both_children():
    sides = set()
    for case_id in VERTEX_ENTRY:
        pts, merge = root(baseline, points(case_id))
        sides |= {s for s, _ in vertex_entries(pts, merge)}
    assert sides == {"left", "right"}


def test_public_float_order_triple_is_a_real_trap():
    assert points("public-float-order") == ASTRA_FLOAT_TRIPLE
    result = baseline.construct(list(ASTRA_FLOAT_TRIPLE))
    pts = sorted(ASTRA_FLOAT_TRIPLE)
    differs = False
    for edge in result.diagram.edges:
        third = ({0, 1, 2} - {edge.site_a, edge.site_b}).pop()
        n, d = event_key(pts[edge.site_a], pts[edge.site_b], pts[third])
        length = hypot(*pair_direction(pts, edge.site_a, edge.site_b))
        finite = edge.t1 if edge.t0 == float("-inf") else edge.t0
        assert finite == (n / d) * length, "baseline 的公開 t 應為 (N/D)*length"
        differs |= (n * length) / d != finite
    assert differs, "(N*length)/D 應至少在一個端點與 (N/D)*length 不同（Astra Q5 的陷阱）"


def test_edge_entry_next_live_edge():
    pts, merge = root(baseline, points("edge-entry-next-live-edge"))
    first = hp_events(pts, merge.after.hp)[0]
    assert first.left_changed and first.q not in child_vertices(pts, merge.left_ids), "應為 edge 內部入口"
    new_owner, old_owner = first.new[0], first.old[0]
    edges = incident(merge.before.left.edges, new_owner)
    assert len(edges) >= 2, "新 owner 在左 child 至少有兩條 edge，入口之後還有下一條活 edge"
    assert any(old_owner not in (e.site_a, e.site_b) for e in edges)


def test_gap_boundary_parallel_rays():
    pts, merge = root(baseline, points("gap-boundary-parallel-rays"))
    (left,), (right,) = merge.before.left.edges, merge.before.right.edges
    assert is_full_line(left) and is_full_line(right)
    assert parallel(pair_direction(pts, left.site_a, left.site_b), pair_direction(pts, right.site_a, right.site_b))


def test_gap_boundary_halfplane_child():
    pts, merge = root(baseline, points("gap-boundary-halfplane-child"))
    assert len(merge.left_ids) == 2
    (edge,) = merge.before.left.edges
    assert is_full_line(edge)


@pytest.mark.parametrize("k", HIGH_DEGREE_STORED)
def test_high_degree_center_cell(k):
    pts, merge = root(baseline, points(f"high-degree-paused-owner-k{k}"))
    assert len(pts) == 2 * k + 2
    center = index_of(pts, (200, 300))
    assert center in merge.left_ids
    assert len(incident(merge.before.left.edges, center)) == k, "中心 cell 在左 child 的度數為 k"
