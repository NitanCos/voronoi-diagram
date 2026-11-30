# Copyright (c) 2026 NitanCos
# NSYSU Design and Analysis of Algorithms — Term Project: Voronoi Diagram (Divide-and-Conquer)

"""dcel 的補充測試（Phase 2D-1，非凍結；依 GPT-6.1 Sol 2C code review「建議新增的非凍結測試」）。

A. 每次 merge 後的拓撲比對：以探針 `capture_topology()`（唯讀）在每次 merge 結束、上一層讀取之前取得
   [lo, hi) 的存活 half-edge，與只用 tests/support/exact_vd.py 精確參考解推得的 cell 邊界逐條比對：
   edge 集合與精確區間、每條 half-edge 的 next（CCW 邊界順序）、prev、twin、單一循環、gap_out／gap_in。
   預期的 next：dest 為有限點時取同一 cell 中 origin 為同一點者（凸 cell 的邊界經過每個頂點一次）；
   dest 在無限遠時取同一 cell 中 origin 在無限遠者（帶狀 cell 有兩條，取不是自己的那條）。
B. 驗證模式（規格 §10.2）各項檢查的負對照：每項只破壞該項檢查的狀態，斷言訊息中出現該項檢查專屬的字句；
   每項都有正向對照（不注入時通過，事件序列與 baseline 相同），注入後還原再確認正常建構不受影響。
   故障注入只寫在本測試中（pytest monkeypatch），dcel 本體沒有開關。
"""

from fractions import Fraction
from random import Random

import pytest

from tests.phase2.differential import assert_same_trace
from tests.phase2.fixtures import all_phase2, grid3_subsets, named
from tests.support.exact_vd import endpoints, exact_edges, sorted_unique
from tests.support.fixtures import general_points, mixed_points
from voronoi.engines import _dcel_merge, _dcel_probe, _dcel_validate, baseline, dcel
from voronoi.exact import NEG_INF, POS_INF, compare, event_key
from voronoi.model import TopologyDiagnosticError

# ---------------------------------------------------------------- A. 每次 merge 後的拓撲比對


def _fraction(key):
    return None if key is NEG_INF or key is POS_INF else Fraction(key[0], key[1])


def expected_topology(pts, lo: int, hi: int) -> dict:
    """只用精確參考解推得 [lo, hi) 的 edge 區間、每條 half-edge 的 next 與 gap 記錄。"""
    exact = exact_edges(pts, range(lo, hi))
    halves = {}  # (owner, other) -> (origin, dest)；None 表示無限遠
    for (a, b), edge in exact.items():
        start, end = endpoints(pts, edge)  # 沿 +w
        halves[(a, b)] = (start, end)
        halves[(b, a)] = (end, start)
    by_owner: dict[int, list] = {}
    for key in halves:
        by_owner.setdefault(key[0], []).append(key)
    nxt = {}
    for owner, keys in by_owner.items():
        for key in keys:
            dest = halves[key][1]
            if dest is not None:
                candidates = [k for k in keys if halves[k][0] == dest]
            else:
                candidates = [k for k in keys if halves[k][0] is None]
                if len(candidates) == 2:
                    candidates = [k for k in candidates if k != key]
            assert len(candidates) == 1, f"參考解在 {key} 的下一條不唯一：{candidates}"
            nxt[key] = candidates[0]
    gaps = {}
    for site in range(lo, hi):
        keys = by_owner.get(site, [])
        gaps[site] = (
            tuple(sorted(k for k in keys if halves[k][1] is None)),
            tuple(sorted(k for k in keys if halves[k][0] is None)),
        )
    return {"edges": {pair: (e.lo, e.hi) for pair, e in exact.items()}, "next": nxt, "gaps": gaps}


def topology_problems(pts, record) -> list[str]:
    lo, hi = record["lo"], record["hi"]
    expected = expected_topology(pts, lo, hi)
    where = f"merge [{lo}, {hi})"
    problems = []
    actual_edges = {pair: (_fraction(a), _fraction(b)) for pair, (a, b) in record["edges"].items()}
    if actual_edges != expected["edges"]:
        missing = sorted(set(expected["edges"]) - set(actual_edges))
        extra = sorted(set(actual_edges) - set(expected["edges"]))
        wrong = sorted(p for p in set(actual_edges) & set(expected["edges"]) if actual_edges[p] != expected["edges"][p])
        problems.append(f"{where}：edge 集合或區間不同（缺 {missing}、多 {extra}、區間不同 {wrong}）")
        return problems
    halves = record["halves"]
    for key, info in sorted(halves.items()):
        if info["next"] != expected["next"][key]:
            problems.append(f"{where}：{key} 的 next 為 {info['next']}，參考解為 {expected['next'][key]}")
        if halves.get(info["next"], {}).get("prev") != key:
            problems.append(f"{where}：{key} 的 next 的 prev 不是它自己")
        if info["twin"] != (key[1], key[0]) or not info["twin_same_edge"]:
            problems.append(f"{where}：{key} 的 twin 不一致")
        if info["refs_dead"]:
            problems.append(f"{where}：{key} 引用 dead edge")
    for site in range(lo, hi):
        keys = [k for k in halves if k[0] == site]
        if keys:
            start, h, steps = keys[0], halves[keys[0]]["next"], 1
            while h != start and steps <= len(keys):
                h, steps = halves[h]["next"], steps + 1
            if steps != len(keys):
                problems.append(f"{where}：site {site} 的 cell 不是單一循環")
        gap_out, gap_in, gap_dead = record["gaps"][site]
        if (gap_out, gap_in) != expected["gaps"][site] or gap_dead:
            problems.append(f"{where}：site {site} 的 gap 記錄 {gap_out}／{gap_in} 與參考解 {expected['gaps'][site]} 不同")
    return problems


def _grid4_subsets(count=100, seed=20261020):
    grid = [(x, y) for x in (100, 200, 300, 400) for y in (100, 200, 300, 400)]
    rng = Random(seed)
    return [tuple(rng.sample(grid, rng.randint(4, 16))) for _ in range(count)]


TOPOLOGY_INPUTS = (
    [(f.id, f.points) for f in all_phase2() if len(set(f.points)) <= 60]
    + [(f"grid3#{i}", s) for i, s in enumerate(grid3_subsets())]
    + [(f"grid4#{i}", s) for i, s in enumerate(_grid4_subsets())]
    + [(f"mixed-n{n}-#{i}", tuple(mixed_points(Random(7000 + 31 * n + i), n))) for n in (5, 8, 12, 20, 30) for i in range(8)]
    + [(f"general-n{n}-#{i}", tuple(general_points(Random(8000 + 31 * n + i), n))) for n in (10, 20, 30) for i in range(7)]
)
TOPOLOGY_SLOW = [(f.id, f.points) for f in all_phase2() if len(set(f.points)) > 60]


def check_topology(label, points):
    pts = sorted_unique(points)
    with _dcel_probe.capture_topology() as records:
        dcel.construct(list(points))
    assert len(records) == max(len(pts) - 1, 0), f"［{label}］攔截到的 merge 數不對"
    problems = [p for record in records for p in topology_problems(pts, record)]
    assert not problems, f"［{label}］拓撲與精確參考解不同：\n  - " + "\n  - ".join(problems[:20])


@pytest.mark.parametrize("label, points", TOPOLOGY_INPUTS, ids=[c[0] for c in TOPOLOGY_INPUTS])
def test_every_merge_topology_matches_exact_reference(label, points):
    check_topology(label, points)


@pytest.mark.slow
@pytest.mark.parametrize("label, points", TOPOLOGY_SLOW, ids=[c[0] for c in TOPOLOGY_SLOW])
def test_large_fixture_topology_matches_exact_reference(label, points):
    check_topology(label, points)


def test_capture_topology_restores_merge_and_is_read_only():
    from voronoi.engines import _dcel_build

    original = _dcel_build._Builder.merge
    points = named()["cell-reentry-two-cuts"].points
    with _dcel_probe.capture_topology() as records:
        assert _dcel_build._Builder.merge is not original
        result = dcel.construct(list(points), validate=True)
    assert _dcel_build._Builder.merge is original
    assert records and result == baseline.construct(list(points))


# ---------------------------------------------------------------- B. 驗證模式各項檢查的負對照（規格 §10.2）

from tests.support.fixtures import custom_by_id  # noqa: E402

M = _dcel_merge._Merge
V = _dcel_validate._Shadow
SOL_SHADOW_POINTS = ((100, 300), (400, 200), (450, 200), (500, 100), (500, 300), (600, 100))


def fixture_points(name: str):
    if name == "sol-shadow":
        return SOL_SHADOW_POINTS
    if name in named():
        return named()[name].points
    return custom_by_id()[name].points


class Once:
    """只在第一次符合條件時注入一次，並記錄是否真的注入了。"""

    def __init__(self) -> None:
        self.done = False

    def take(self) -> bool:
        if self.done:
            return False
        self.done = True
        return True


def _drop_one_hit(monkeypatch, once):
    original = M.collect_hits

    def wrapped(self, *args, **kwargs):
        hits = original(self, *args, **kwargs)
        if len(hits) >= 2 and once.take():
            return hits[:-1]
        return hits

    monkeypatch.setattr(M, "collect_hits", wrapped)


def _mark_hit_certified(monkeypatch, once):
    original = M.collect_hits

    def wrapped(self, *args, **kwargs):
        hits = original(self, *args, **kwargs)
        if hits and once.take():
            hits[0][0].edge.certified = True
        return hits

    monkeypatch.setattr(M, "collect_hits", wrapped)


def _drop_tie_owner(monkeypatch, once):
    original = M.tie

    def wrapped(self, side, hits, px, py, best, notes):
        owners, rotation = original(self, side, hits, px, py, best, notes)
        current = px if side == _dcel_merge.LEFT else py
        if len(owners) >= 3 and once.take():
            owners = [o for o in owners if o != max(o for o in owners if o != current)]
        return owners, rotation

    monkeypatch.setattr(M, "tie", wrapped)


def _undo_one_truncation(monkeypatch, once):
    original = M.truncate

    def wrapped(self, edge, z):
        before = (edge.lo, edge.hi, edge.lo_witness, edge.hi_witness)
        original(self, edge, z)
        if not edge.dead and (edge.lo, edge.hi) != before[:2] and once.take():
            edge.lo, edge.hi, edge.lo_witness, edge.hi_witness = before
            edge.public = None

    monkeypatch.setattr(M, "truncate", wrapped)


def _lemma_e(monkeypatch, once):
    original = M.anchor

    def wrapped(self, side, hits, rotation, old_owner, new_owner, sg, best, notes):
        if any(s == side for _, s in hits) and once.take():
            new_owner = old_owner
        return original(self, side, hits, rotation, old_owner, new_owner, sg, best, notes)

    monkeypatch.setattr(M, "anchor", wrapped)


def _vertex_anchor_alive(monkeypatch, once):
    original = M.anchor

    def wrapped(self, side, hits, rotation, old_owner, new_owner, sg, best, notes):
        result = original(self, side, hits, rotation, old_owner, new_owner, sg, best, notes)
        if result is not None and result[0] == "vertex":
            hit_edges = [g.edge for g, _ in hits]
            alive = [h for h in rotation if not any(h.edge is e for e in hit_edges)]
            if alive and once.take():
                return "vertex", alive[0]
        return result

    monkeypatch.setattr(M, "anchor", wrapped)


def _vertex_anchor_as_edge(monkeypatch, once):
    original = M.anchor

    def wrapped(self, *args, **kwargs):
        result = original(self, *args, **kwargs)
        if result is not None and result[0] == "vertex" and once.take():
            return "edge", result[1]
        return result

    monkeypatch.setattr(M, "anchor", wrapped)


def _inflate_dead_link_steps(monkeypatch, once):
    original = V.final_check

    def wrapped(self):
        if once.take():
            self.merge.counter.dead_link_steps += 10**6
        return original(self)

    monkeypatch.setattr(V, "final_check", wrapped)


def _certify_hit_edge(monkeypatch, once):
    original = M.strictly_negative

    def wrapped(self, edge, opposite):
        result = original(self, edge, opposite)
        if result and once.take():
            edge.hit = True
        return result

    monkeypatch.setattr(M, "strictly_negative", wrapped)


def _mark_unhit_edge(monkeypatch, once):
    original = V.replay_a02

    def wrapped(self, px, py, notes):
        for edge in self.merge.child_edges:
            if not edge.hit and not edge.dead and id(edge) not in self.touched and once.take():
                edge.hit = True
                break
        return original(self, px, py, notes)

    monkeypatch.setattr(V, "replay_a02", wrapped)


def _shift_surviving_interval(monkeypatch, once):
    original = V.final_check

    def wrapped(self):
        for edge in self.merge.child_edges:
            if not edge.dead and id(edge) not in self.touched and edge.lo is not NEG_INF and once.take():
                edge.lo = (edge.lo[0] - edge.lo[1], edge.lo[1])
                break
        return original(self)

    monkeypatch.setattr(V, "final_check", wrapped)


def _corrupt_structure(kind):
    """§2.6：在手術之後、結構檢查之前破壞一項；只破壞該項所檢查的狀態。"""

    def install(monkeypatch, once):
        original = _dcel_validate.check_structure
        dead_edges = []
        original_final = V.final_check

        def remember(self):
            dead_edges[:] = [e for e in self.merge.child_edges if e.dead]
            return original_final(self)

        monkeypatch.setattr(V, "final_check", remember)

        def wrapped(builder, context, edges, site_ids, *, collinear):
            if not once.done:
                if kind == "next" and _corrupt_next(edges):
                    once.take()
                elif kind == "endpoint" and _corrupt_endpoint(builder, edges):
                    once.take()
                elif kind == "gap" and _corrupt_gap(builder, site_ids):
                    once.take()
                elif kind == "cycle" and collinear and _corrupt_cycle(builder, site_ids):
                    once.take()
                elif kind == "orphan" and dead_edges and _corrupt_orphan(edges, dead_edges):
                    once.take()
                elif kind == "twin" and len(edges) >= 2:
                    edges[0].h_b.edge = edges[1]
                    once.take()
            return original(builder, context, edges, site_ids, collinear=collinear)

        monkeypatch.setattr(_dcel_validate, "check_structure", wrapped)

    return install


def _corrupt_next(edges) -> bool:
    for edge in edges:
        h = edge.h_a
        if h.next.next is not h and h.next.next is not h.next:
            h.next = h.next.next
            return True
    return False


def _corrupt_endpoint(builder, edges) -> bool:
    """把一條 edge 的有限上端點換成另一個合法 witness 的 key：區間與 witness 仍合法，只有端點不相接。"""
    pts = builder.pts
    for edge in edges:
        if edge.hi is POS_INF:
            continue
        for c in range(len(pts)):
            if c in (edge.a, edge.b):
                continue
            key = event_key(pts[edge.a], pts[edge.b], pts[c])
            if key is not None and compare(key, edge.lo) > 0 and compare(key, edge.hi) != 0:
                edge.hi, edge.hi_witness, edge.public = key, c, None
                return True
    return False


def _corrupt_gap(builder, site_ids) -> bool:
    for site in site_ids:
        cell = builder.cells[site]
        if cell.gap_out:
            cell.gap_out = cell.gap_out[1:]
            return True
    return False


def _corrupt_cycle(builder, site_ids) -> bool:
    """帶狀 cell 的兩條完整直線各自成自環：端點規則仍成立（都在無限遠），只違反單一循環。"""
    for site in site_ids:
        cell = builder.cells[site]
        if len(cell.gap_out) == 2:
            for h in cell.gap_out:
                h.next = h.prev = h
            return True
    return False


def _corrupt_orphan(edges, dead_edges) -> bool:
    dead = dead_edges[0].h_a
    for edge in edges:
        h = edge.h_a
        if h.owner == dead.owner:
            h.next = dead
            return True
    return False


NEGATIVE_CONTROLS = [
    # (§10.2 項目, fixture, 注入, 預期訊息)
    ("1-hits", "square", _drop_one_hit, "命中集合不同"),
    ("1-certified-candidate", "square", _mark_hit_certified, "影子在 F1(b) 判定刪除的 edge 上看到最小候選"),
    ("2-tie", "same-side-tie", _drop_tie_owner, "局部 tie 收集"),
    ("3-a02-interval", "cell-reentry-two-cuts", _undo_one_truncation, "命中 edge 的影子區間"),
    ("3-hit-vs-touched", "cell-reentry-two-cuts", _mark_unhit_edge, "hit 集合與影子 touched 集合不同"),
    ("4-lemma-e", "cell-reentry-two-cuts", _lemma_e, "Lemma E 違反"),
    ("4-vertex-g0", "vertex-entry-left", _vertex_anchor_alive, "頂點入口的 g0 沒有被 A-02 刪除"),
    ("4-edge-h-prime", "vertex-entry-left", _vertex_anchor_as_edge, "edge 入口的 h′ 已 dead"),
    ("4-dead-link-steps", "cell-reentry-two-cuts", _inflate_dead_link_steps, "dead_link_steps="),
    ("4-certified-never-hit", "sol-shadow", _certify_hit_edge, "F1(b) 判定刪除了本次 merge 命中過的 edge"),
    ("5-surviving-interval", "same-coordinate-different-child-vertex", _shift_surviving_interval, "存活 edge 的影子區間"),
    ("6-next-prev", "sol-shadow", _corrupt_structure("next"), "next／prev 不一致"),
    ("6-endpoint", "sol-shadow", _corrupt_structure("endpoint"), "端點不相接"),
    ("6-gap-record", "sol-shadow", _corrupt_structure("gap"), "gap_out／gap_in 記錄與實際無限端 half-edge 不符"),
    ("6-single-cycle", "collinear-strip-three", _corrupt_structure("cycle"), "不是單一循環"),
    ("6-orphan", "sol-shadow", _corrupt_structure("orphan"), "orphan"),
    ("6-twin-identity", "sol-shadow", _corrupt_structure("twin"), "twin 不一致"),
]


@pytest.mark.parametrize("item, fixture, install, needle", NEGATIVE_CONTROLS, ids=[c[0] for c in NEGATIVE_CONTROLS])
def test_validation_check_has_its_own_negative_control(monkeypatch, item, fixture, install, needle):
    points = list(fixture_points(fixture))
    # 正向對照：不注入時通過，且事件序列與 baseline 相同。
    assert_same_trace(points, baseline, dcel, label=f"{fixture}（未注入）", validate=True)
    once = Once()
    install(monkeypatch, once)
    with pytest.raises(TopologyDiagnosticError) as info:
        dcel.construct(points, validate=True)
    assert once.done, f"{item}：故障注入沒有作用（fixture {fixture} 沒有走到該路徑）"
    first_line = str(info.value).splitlines()[0]
    assert needle in str(info.value), f"{item}：預期由「{needle}」抓到，實際為：{first_line}"
    monkeypatch.undo()
    assert_same_trace(points, baseline, dcel, label=f"{fixture}（注入後還原）", validate=True)
