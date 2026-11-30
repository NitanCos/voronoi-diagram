# Copyright (c) 2026 NitanCos
# NSYSU Design and Analysis of Algorithms — Term Project: Voronoi Diagram (Divide-and-Conquer)

"""S-01／S-02 診斷（GPT-6.1 Sol 審查，A-03 第 8 款）的白箱故障注入測試。

以 monkeypatch 將 `baseline._Builder` 換成在 __init__ 記錄 self 的子類別取得私有狀態，
不依賴 CPython generator 的 frame 結構。注入只修改私有 edge／HP 片段，預期 engine 拋出
附子問題範圍與階段標示的 TopologyDiagnosticError；另確認合法輸入不受新檢查影響。
"""

import re

import pytest

from tests.support.fixtures import load_custom, official_groups
from voronoi.engines import baseline
from voronoi.exact import NEG_INF, POS_INF, compare, event_key
from voronoi.hull import bridges, convex_hull
from voronoi.model import AfterMerge, BeforeMerge, TopologyDiagnosticError

# Sol 審查使用的九點多重共圓集合；根 merge 的 upper bridge 端點有帶有限端點的 incident edge。
NESTED_TIES = [
    (100, 300), (180, 140), (180, 460), (300, 100), (300, 300),
    (300, 500), (420, 140), (420, 460), (500, 300),
]
# 一般位置 16 點；根 merge 的 HP 不經過 sites 1、3、13～15，其間 edge 只由 4.6 代表點刪除讀取。
SCATTERED = [
    (60, 80), (150, 420), (210, 190), (90, 300), (260, 520), (300, 60), (330, 300), (380, 450),
    (420, 150), (470, 560), (520, 260), (560, 420), (130, 560), (240, 320), (480, 40), (570, 120),
]


@pytest.fixture
def builders(monkeypatch):
    recorded = []

    class Recording(baseline._Builder):
        def __init__(self, *args, **kwargs):
            super().__init__(*args, **kwargs)
            recorded.append(self)

    monkeypatch.setattr(baseline, "_Builder", Recording)
    return recorded


def pause_at_root(points, recorded):
    generator = baseline.iter_construct(points)
    for event in generator:
        if isinstance(event, BeforeMerge) and event.depth == 0:
            return generator, recorded[-1], event
    raise AssertionError("沒有根 BeforeMerge")


def run_to_end(generator) -> None:
    for _ in generator:
        pass


def assert_context(message: str, stage: str, subproblem: str | None = None) -> None:
    assert f"階段：{stage}" in message
    if subproblem is None:
        assert re.search(r"子問題 \[\d+, \d+\)", message)
    else:
        assert f"子問題 {subproblem}" in message
    assert "upper bridge" in message and "lower bridge" in message


def finite_end(edge) -> str | None:
    if edge.lo is not NEG_INF:
        return "lo"
    if edge.hi is not POS_INF:
        return "hi"
    return None


def upper_bridge_edge(builder, event):
    """根 merge 第一個 _next_event 必讀的候選：upper bridge 端點上有有限端點的 incident edge。"""
    pts, n, mid = builder.pts, len(builder.pts), event.split.right_site
    upper, _ = bridges(pts, range(0, mid), range(mid, n), convex_hull(pts, range(n)))
    for site in upper:
        for eid in sorted(builder.incident[site]):
            edge = builder.edges[eid]
            end = finite_end(edge)
            if end is not None:
                return edge, end
    raise AssertionError("upper bridge 端點沒有帶有限端點的 edge")


def mismatched_witness(builder, edge, key) -> int:
    pts = builder.pts
    for i in range(len(pts)):
        if i in (edge.a, edge.b):
            continue
        rebuilt = event_key(pts[edge.a], pts[edge.b], pts[i])
        if rebuilt is not None and compare(rebuilt, key) != 0:
            return i
    raise AssertionError("找不到重建出不同 key 的 site")


# ---------------------------------------------------------------- S-01：_next_event 候選


@pytest.mark.parametrize("damage", ["missing", "owner", "mismatched", "out_of_range", "denominator"])
def test_next_event_rejects_invalid_endpoint(builders, damage):
    generator, builder, event = pause_at_root(NESTED_TIES, builders)
    edge, end = upper_bridge_edge(builder, event)
    key = getattr(edge, end)
    if damage == "missing":
        setattr(edge, f"{end}_witness", None)
        expected = "witness None 不是 owners"
    elif damage == "owner":
        setattr(edge, f"{end}_witness", edge.a)
        expected = f"witness {edge.a} 不是 owners"
    elif damage == "mismatched":
        setattr(edge, f"{end}_witness", mismatched_witness(builder, edge, key))
        expected = "與已存 key"
    elif damage == "out_of_range":
        setattr(edge, f"{end}_witness", len(builder.pts))
        expected = "不是 owners"
    else:
        setattr(edge, end, (-key[0], -key[1]))
        expected = "分母 D≤0"
    with pytest.raises(TopologyDiagnosticError) as caught:
        run_to_end(generator)
    message = str(caught.value)
    assert "已存在的有限端點不合法" in message and expected in message
    assert_context(message, baseline.HP_LOOP_STAGE, f"[0, {len(NESTED_TIES)})")
    assert f"edge ({edge.a},{edge.b})" in message


# ---------------------------------------------------------------- S-01：4.6 代表點刪除


def test_representative_deletion_rejects_invalid_endpoint(builders):
    hp_sites = set()
    for event in baseline.iter_construct(SCATTERED):
        if isinstance(event, AfterMerge) and event.depth == 0:
            hp_sites = {site for edge in event.hp for site in (edge.site_a, edge.site_b)}
    generator, builder, _ = pause_at_root(SCATTERED, builders)
    # owners 都不是根 HP 的 SG site：_next_event 不會讀到，只有 4.6 會讀其端點。
    edge, end = next(
        (edge, finite_end(edge))
        for _, edge in sorted(builder.edges.items())
        if not {edge.a, edge.b} & hp_sites and finite_end(edge) is not None
    )
    setattr(edge, f"{end}_witness", None)
    with pytest.raises(TopologyDiagnosticError) as caught:
        run_to_end(generator)
    message = str(caught.value)
    assert "已存在的有限端點不合法" in message
    assert_context(message, baseline.DELETION_STAGE, f"[0, {len(SCATTERED)})")
    assert f"相關 edge：edge ({edge.a},{edge.b})" in message
    assert "本次 merge 最後事件：舊 SG" in message
    assert "不適用：active SG" in message


# ---------------------------------------------------------------- S-01：HP 片段寫入


def test_hp_segment_rejects_invalid_witness(monkeypatch):
    original_next, original_sites = baseline._Builder._next_event, baseline._Builder._event_sites
    swapped = {}

    def corrupt_next(self, context, px, py, s_cur, cur_witness):
        best, hits, notes = original_next(self, context, px, py, s_cur, cur_witness)
        if best is not None and not swapped:
            eid, third, is_left = hits[0]
            pts = self.pts
            # 多重共圓時其他 tie site 會重建同一 key；只取重建不同 key（或共線）的 site。
            bad = next(
                i for i in range(len(pts)) if i not in (px, py)
                and ((key := event_key(pts[px], pts[py], pts[i])) is None or compare(key, best) != 0)
            )
            swapped.update(real=third, bad=bad, pending=True)
            hits = [(eid, bad, is_left), *hits[1:]]
        return best, hits, notes

    def restore_sites(self, context, px, py, third, *rest):
        # 只讓寫入 HP 片段的 witness 損壞；A／B 收集仍用真正的事件第三點（僅還原一次）。
        if swapped.get("pending"):
            swapped["pending"] = False
            third = swapped["real"]
        return original_sites(self, context, px, py, third, *rest)

    monkeypatch.setattr(baseline._Builder, "_next_event", corrupt_next)
    monkeypatch.setattr(baseline._Builder, "_event_sites", restore_sites)
    with pytest.raises(TopologyDiagnosticError) as caught:
        baseline.construct(NESTED_TIES)
    message = str(caught.value)
    assert "HP 片段端點不合法：上端點" in message
    assert_context(message, baseline.HP_LOOP_STAGE)


# ---------------------------------------------------------------- S-02：公開轉接


def both_finite(edge) -> bool:
    return edge.lo is not NEG_INF and edge.hi is not POS_INF


@pytest.mark.parametrize("target", ["hp", "child", "ray"])
def test_public_conversion_error_carries_merge_context(monkeypatch, target):
    """反向區間：hp／child 為兩端有限的 HP edge／子 VD edge；ray 為 sentinel 換到錯誤一端。"""
    original_merge = baseline._Builder.merge
    n = len(NESTED_TIES)
    reversed_edges = []

    def reverse_after_merge(self, lo, mid, hi, left_eids, right_eids):
        hull, merged, hp_eids, context = original_merge(self, lo, mid, hi, left_eids, right_eids)
        if hi - lo == n:
            pool = hp_eids if target != "child" else sorted(merged - set(hp_eids))
            wanted = (lambda e: not both_finite(e)) if target == "ray" else both_finite
            edge = next(self.edges[eid] for eid in pool if wanted(self.edges[eid]))
            edge.lo, edge.hi = edge.hi, edge.lo
            edge.lo_witness, edge.hi_witness = edge.hi_witness, edge.lo_witness
            edge.public = None
            reversed_edges.append(edge)
        return hull, merged, hp_eids, context

    monkeypatch.setattr(baseline._Builder, "merge", reverse_after_merge)
    with pytest.raises(TopologyDiagnosticError) as caught:
        baseline.construct(NESTED_TIES)
    message = str(caught.value)
    edge = reversed_edges[0]
    stage = baseline.SNAPSHOT_STAGE if target == "child" else baseline.HP_STAGE
    assert "公開轉接結果非有限或破壞區間次序" in message
    assert_context(message, stage, f"[0, {n})")
    assert f"相關 edge：edge ({edge.a},{edge.b})" in message
    assert "本次 merge 最後事件：舊 SG" in message
    assert "不適用：active SG" in message


# ---------------------------------------------------------------- 合法輸入不受影響


LEGAL_SETS = [
    *(fixture for name in ("degenerate.in", "amendments.in", "astra_review.in", "r03_numerics.in")
      for fixture in load_custom(name)),
    *official_groups("vd_testdata.in"),
]


@pytest.mark.parametrize("fixture", LEGAL_SETS, ids=lambda fixture: fixture.id)
def test_legal_inputs_pass_new_checks(fixture):
    result = baseline.construct(fixture.points)
    assert len(result.diagram.site_ids) == len(set(fixture.points))


# ---------------------------------------------------------------- Phase 2C：dcel 驗證模式的負對照（GPT-6.1 Sol 2C code review）
#
# 以下是刻意的私有狀態故障注入（只寫在測試中，以 monkeypatch 實作，dcel 本體沒有開關），
# 用來確認驗證模式的影子 oracle 不依賴 fast path 的 bookkeeping（P2C-S-01），以及 port_links 的計數單位（P2C-S-03）。

from voronoi.engines import _dcel_validate, dcel  # noqa: E402

# Sol P2C-S-01 的重現點集：根 merge 中 left child 的 edge (0,2) 由 F1(b) 判定刪除。
SOL_SHADOW_POINTS = [(100, 300), (400, 200), (450, 200), (500, 100), (500, 300), (600, 100)]


def _inject_before_root_final_check(monkeypatch, mutate):
    """在根 merge 的 final_check 之前改動 certified edge (0,2) 的 fast path 狀態。"""
    n = len(set(SOL_SHADOW_POINTS))
    applied = []
    original = _dcel_validate._Shadow.final_check

    def injected(self):
        merge = self.merge
        if (merge.lo, merge.hi) == (0, n):
            edge = next(e for e in merge.child_edges if (e.a, e.b) == (0, 2))
            assert edge.certified and edge.dead, "前提：edge (0,2) 在根 merge 由 F1(b) 判定刪除"
            mutate(edge)
            applied.append(edge)
        return original(self)

    monkeypatch.setattr(_dcel_validate._Shadow, "final_check", injected)
    return applied


def _dead_only(edge):
    edge.dead = False


def _dead_and_poison_hit(edge):
    edge.dead = False
    edge.hit = True


@pytest.mark.parametrize("mutate", [_dead_only, _dead_and_poison_hit], ids=["dead-only", "dead-and-poison-hit"])
def test_dcel_shadow_dead_oracle_does_not_read_fast_hit(monkeypatch, mutate):
    applied = _inject_before_root_final_check(monkeypatch, mutate)
    with pytest.raises(TopologyDiagnosticError) as info:
        dcel.construct(SOL_SHADOW_POINTS, validate=True)
    assert applied, "故障注入沒有作用到根 merge"
    assert "驗證" in str(info.value)
    monkeypatch.undo()
    assert dcel.construct(SOL_SHADOW_POINTS, validate=True) == baseline.construct(SOL_SHADOW_POINTS)


def test_dcel_shadow_checks_its_own_endpoint_witnesses(monkeypatch):
    """影子以自己保存的區間與 witness 做 S-01 檢查：只損壞影子的副本（fast path 不變）也必須被抓到。"""
    original = _dcel_validate._Shadow.__init__
    corrupted = []

    def init(self, merge):
        original(self, merge)
        if (merge.lo, merge.hi) == (0, len(set(SOL_SHADOW_POINTS))):
            for edge in merge.child_edges:
                record = self.interval[id(edge)]
                if record[0] is not NEG_INF:
                    record[2] = edge.a  # witness 改成 owner 本身：S-01 條件不成立
                    corrupted.append(edge)
                    break

    monkeypatch.setattr(_dcel_validate._Shadow, "__init__", init)
    with pytest.raises(TopologyDiagnosticError) as info:
        dcel.construct(SOL_SHADOW_POINTS, validate=True)
    assert corrupted and "影子" in str(info.value)
    monkeypatch.undo()
    assert dcel.construct(SOL_SHADOW_POINTS, validate=True) == baseline.construct(SOL_SHADOW_POINTS)


def test_dcel_collinear_port_links_count_next_transitions():
    """P2C-S-03：port_links＝成功建立的 incoming→outgoing next 轉移數；半平面→帶狀每個 cell 加 2。"""
    stats = []
    dcel.construct([(20 * i, 100) for i in range(8)], stats=stats)
    assert stats[-1].port_links == 4
    # 兩個單點 merge：單點→半平面各加 1。
    assert stats[0].size == 2 and stats[0].port_links == 2
