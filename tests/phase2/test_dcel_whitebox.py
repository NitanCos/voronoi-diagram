# Copyright (c) 2026 NitanCos
# NSYSU Design and Analysis of Algorithms — Term Project: Voronoi Diagram (Divide-and-Conquer)

"""dcel 白箱測試：只經由探針模組 `voronoi.engines._dcel_probe`（2C 撰寫、不凍結）。

測試不讀 dcel 的類別、欄位或建構方式，2C 可自由調整內部實作。**凍結的是以下三個介面的語意
與 4 個 mutation 名稱**（學生決定，2026-10-19）；探針之後可以增加 mutation。若 2C 發現某個介面
無法實作，停止並回報，不得修改本檔。探針不存在時本檔全部 skip。

1. `ring(k)`（規格 §8.6 live ring）：回傳一個 cell 的 k 條 half-edge 構成的 ring 物件 `r`，
   必須是 dcel 實際使用的 ring 類別或其薄包裝（薄包裝以 `r.impl` 指向 dcel 物件；見 test_guard.py），
   不得另外實作一份。half-edge 以 0..k−1 編號，初始掃描順序與拓撲順序相同：
   `scan_next(i) = next(i) = (i+1) mod k`。
   - `r.kill(i)`：以 dcel 實際的 kill／unlink 刪除第 i 條（之後不再是活的）。
   - `r.live_next(i)`：沿**原本的循環掃描順序**，從 i 往後第一條活 half-edge 的編號；
     i 是活的且是唯一的活 half-edge 時回傳 i（非空自環）；沒有活 half-edge 時回傳 None。
     i 本身已 dead（dead 錨點）時同樣適用。
   - `r.live_count`：目前活 half-edge 的數量（屬性，int）。
   - `r.links()`：拓撲鏈接，回傳 `(next_tuple, prev_tuple)`，各為長度 k 的編號 tuple；kill 不得改變它。
2. `strip_entry_gap(points, px, py, owner, neighbors)`（規格 §8.4 帶狀 cell 的缺口選擇）：
   points 為整數點序列；px、py 為初始 SG 的 index（x=P_x、y=P_y，w=J(y−x)）；owner 為 active cell
   的 owner o 的 index；neighbors 為 o 在同一 child 中相鄰共線 site z 的 index。回傳所選缺口的
   整數方向向量 d（int 分量）：d 與帶狀方向平行，且 r·d>0（r=−w）。r 與帶狀方向不平行，或任一 z
   不滿足 `B>0`／`B=0 且 C≥0` 時，拋出 TopologyDiagnosticError。全部 int 運算。
3. `MUTATIONS`（含下列 4 個名稱的集合）與 `construct_mutated(points, name, *, validate=True)`：
   與 `dcel.construct` 相同，但只在探針內以 monkeypatch 或包裝套用指定的故障注入（不得在 dcel 的
   fast path 加入開關或分支），結束後必須還原。4 個名稱的語意：
   - `omit_vertex_twins`：頂點事件的 ports 候選只收旋轉得到的 outgoing half-edge，不收其 twin（P2V1-S-02）。
   - `shadow_keeps_a02`：驗證模式的影子狀態不排除、也不記錄 A-02 dead 的 edge（P2V1-S-03）。
   - `self_loop_as_empty`：live ring 只剩一條活 half-edge 時當成空 cell，游標設為 None（P2V1-S-01、S8）。
   - `advance_edge_entry_cursor`：edge 入口時游標設為 live_next(live_next(h′))，多推一格（§6.5 的對照組）。
"""

import pytest

from tests.phase2.differential import assert_same_trace
from tests.phase2.fixtures import named
from voronoi.model import TopologyDiagnosticError

probe = pytest.importorskip("voronoi.engines._dcel_probe")

FIX = named()


# ---------------------------------------------------------------- 1. live ring（live-ring-two-to-one-to-zero）

def assert_links_unchanged(r, before):
    assert r.links() == before, "kill 不得改變拓撲鏈接 next／prev"


def test_ring_initial_topology_is_cyclic():
    r = probe.ring(4)
    nxt, prv = r.links()
    assert nxt == (1, 2, 3, 0) and prv == (3, 0, 1, 2)
    assert r.live_count == 4
    assert [r.live_next(i) for i in range(4)] == [1, 2, 3, 0]


def test_ring_two_to_one_to_zero():
    r = probe.ring(2)
    links = r.links()
    r.kill(0)
    assert r.live_count == 1
    assert r.live_next(1) == 1, "只剩一條時是非空自環，live_next 回到自己"
    assert r.live_next(0) == 1, "dead 錨點解析到唯一的活 half-edge"
    assert_links_unchanged(r, links)
    r.kill(1)
    assert r.live_count == 0
    assert r.live_next(0) is None and r.live_next(1) is None, "1→0 才為空"
    assert_links_unchanged(r, links)


def test_ring_single_half_edge_is_a_self_loop():
    r = probe.ring(1)
    assert r.live_count == 1 and r.live_next(0) == 0
    r.kill(0)
    assert r.live_count == 0 and r.live_next(0) is None


def test_ring_dead_anchor_chains_resolve_in_cyclic_order():
    r = probe.ring(5)
    links = r.links()
    r.kill(1)
    assert r.live_next(0) == 2 and r.live_next(1) == 2
    r.kill(2)
    assert r.live_next(0) == 3
    assert r.live_next(1) == 3, "dead 錨點 1 → dead 2 → 活的 3"
    r.kill(4)
    assert r.live_next(3) == 0 and r.live_next(4) == 0
    assert r.live_count == 2
    r.kill(0)
    assert r.live_next(3) == 3 and r.live_next(1) == 3 and r.live_count == 1
    assert_links_unchanged(r, links)


def test_ring_kill_order_does_not_matter_for_resolution():
    r = probe.ring(5)
    r.kill(2)
    r.kill(1)
    assert r.live_next(1) == 3 and r.live_next(2) == 3 and r.live_next(0) == 3


# ---------------------------------------------------------------- 2. 帶狀 cell 的缺口選擇（gap-boundary-directions）

def _dot(u, v):
    return u[0] * v[0] + u[1] * v[1]


def _parallel(u, v):
    return u[0] * v[1] - u[1] * v[0] == 0


def _r(points, px, py):
    (x0, y0), (x1, y1) = points[px], points[py]
    return (y1 - y0, -(x1 - x0))  # r = −w，w = J(y−x) = (−(y1−y0), x1−x0)


STRIP_CASES = [
    # (說明, points, px, py, owner, neighbors, 帶狀方向)
    ("水平共線、owner 為左側 P_x", [(300, 300), (320, 300), (200, 300), (400, 300)], 0, 1, 0, (2, 3), (0, 1)),
    ("水平共線、owner 為右側 P_y", [(280, 300), (300, 300), (200, 300), (400, 300)], 0, 1, 1, (2, 3), (0, 1)),
    ("垂直共線、owner 為左側 P_x", [(300, 300), (300, 320), (300, 200), (300, 400)], 0, 1, 0, (2, 3), (1, 0)),
]


@pytest.mark.parametrize("label, points, px, py, owner, neighbors, strip", STRIP_CASES, ids=[c[0] for c in STRIP_CASES])
def test_strip_entry_gap_direction(label, points, px, py, owner, neighbors, strip):
    d = probe.strip_entry_gap(points, px, py, owner, neighbors)
    assert all(isinstance(c, int) for c in d), "缺口方向必須是整數向量（全程 int 運算）"
    assert d != (0, 0) and _parallel(d, strip), "缺口方向應與帶狀方向平行"
    assert _dot(_r(points, px, py), d) > 0, "應選入口方向 r=−w 那一側的缺口"


def test_strip_entry_gap_rejects_non_parallel_entry():
    points = [(300, 300), (320, 310), (200, 300), (400, 300)]
    with pytest.raises(TopologyDiagnosticError):
        probe.strip_entry_gap(points, 0, 1, 0, (2, 3))


def test_strip_entry_gap_rejects_failed_offset_check():
    # HP 為 x=400 的直線，不在 owner (300,300) 的帶狀 cell x∈[250,350] 內：z=(400,300) 的 B=0、C=−10000<0。
    points = [(300, 300), (500, 300), (200, 300), (400, 300)]
    with pytest.raises(TopologyDiagnosticError):
        probe.strip_entry_gap(points, 0, 1, 0, (2, 3))


# ---------------------------------------------------------------- 3. 故障注入（驗證模式不是空的）

MUTATION_CASES = [
    (
        "omit_vertex_twins",
        "vertex-star-all-owner-ports",
        "預期拋出 TopologyDiagnosticError：12 點共圓事件有 8 個中間 owner，漏收 twin 後它們只有 outgoing、"
        "沒有 incoming，ports 配對規則（§9.4.1「其他情況都拋出診斷」）在 fast 與驗證模式都會拋出。",
    ),
    (
        "shadow_keeps_a02",
        "shadow-excludes-a02-only",
        "預期拋出 TopologyDiagnosticError：根 merge 有 A-02 刪除（test_named_fixtures 已確認）；影子不記錄 A-02 時，"
        "merge 結束的集合比較（§10.2 第 5 項）得到 dead_fast ≠ 影子 A-02 ∪ 代表點刪除。這是只影響驗證模式的故障，"
        "fast path 輸出不變，所以不會表現為事件序列不同。",
    ),
    (
        "self_loop_as_empty",
        "fi-live-self-loop-entry",
        "預期拋出 TopologyDiagnosticError：第一個事件後新 left cell 只剩 edge (0,1) 的自環，被當成空時左游標為 None；"
        "第三個事件 (150,350) 是左側命中，左側漏掉它，驗證模式的影子候選搜尋（§10.2 第 1 項）會得到不同的 best／hits，"
        "或兩側都無候選而觸發「非終端 pair 無有效前進候選」；兩者都是 TopologyDiagnosticError。",
    ),
    (
        "advance_edge_entry_cursor",
        "edge-entry-next-live-edge",
        "預期拋出 TopologyDiagnosticError：根 merge 第一個事件是左側 edge 入口，新 owner 還有下一條活 edge e1；"
        "e1 從被截掉的負側弧之後開始，只能是 (a) 命中或 (b) 判定刪除。多推一格跳過 e1：若為 (a)，影子候選搜尋得到不同的 best；"
        "若為 (b)，e1 不會再被游標經過而未刪除，merge 結束的代表點集合比較不一致。驗證模式兩種情形都拋出診斷。",
    ),
]


def test_mutation_names_are_registered():
    assert {name for name, _, _ in MUTATION_CASES} <= set(probe.MUTATIONS)


@pytest.mark.parametrize("name, case_id, expectation", MUTATION_CASES, ids=[c[0] for c in MUTATION_CASES])
def test_mutation_is_detected_by_validate_mode(dcel, baseline, name, case_id, expectation):
    points = FIX[case_id].points
    assert_same_trace(points, baseline, dcel, label=f"{case_id}（未注入）", validate=True)
    with pytest.raises(TopologyDiagnosticError):
        probe.construct_mutated(list(points), name, validate=True)
    # 故障注入必須只在探針內、結束後還原：之後的正常建構不受影響。
    assert_same_trace(points, baseline, dcel, label=f"{case_id}（注入後還原）", validate=True)


def test_both_sides_vertex_entry_validates(dcel, baseline):
    """live-ring-two-to-one-to-zero 的黑箱部分：兩側同時頂點入口、dead 錨點 g0。"""
    points = FIX["vertex-entry-both-sides-same-event"].points
    assert_same_trace(points, baseline, dcel, label="vertex-entry-both-sides-same-event", validate=True)
