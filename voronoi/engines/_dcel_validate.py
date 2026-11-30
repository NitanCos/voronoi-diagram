# Copyright (c) 2026 NitanCos
# NSYSU Design and Analysis of Algorithms — Term Project: Voronoi Diagram (Divide-and-Conquer)

"""dcel 的驗證模式（`validate=True`；規格 v1.2 §10.2、§2.6；AMENDMENTS A-06 第 3 款）。成本 O(m²)，只用於測試。

影子狀態與 fast path 分開：自己的 incident 索引、merge 開始時的區間與端點 witness 副本、`alive`（child edge
減去影子自己判定的 A-02 dead；F1(b) 判定刪除的 edge 仍保留，與 baseline 相同）、`touched`（影子自己的完整搜尋
命中過的 edge），不讀 live ring、游標，也不以 fast path 的 dead／hit 做分類（P2C-S-01）。影子在候選搜尋與代表點
判定前，以自己的副本做與 baseline 相同的有限端點檢查（S-01）。
每個有限事件：影子候選搜尋（baseline `_next_event` 的同一演算法）、全子問題 incircle tie 檢查（baseline
`_event_sites` 的同一演算法）、以影子自己的 hits 重播 A-02。merge 結束：dead 集合 = 影子 A-02 ∪ 代表點判定刪除
（只對未命中的 edge，baseline `_closer_opposite` 的同一公式），並比較存活區間；手術後檢查 §2.6 的全部不變量。
任何不一致都立刻拋出 TopologyDiagnosticError，不以影子的結果接手。
"""

from voronoi.engines._dcel_merge import LEFT, exact_point, interval_problem
from voronoi.exact import NEG_INF, POS_INF, compare, event_key, incircle, normalize, representative, side_coefficients

VALIDATE_STAGE = "驗證模式"


def _same_key(p, q) -> bool:
    if p is NEG_INF or p is POS_INF or q is NEG_INF or q is POS_INF:
        return p is q
    return compare(p, q) == 0


class _Shadow:
    def __init__(self, merge) -> None:
        self.merge = merge
        self.pts = merge.pts
        self.incident: dict[int, list] = {}
        self.interval: dict[int, list] = {}
        self.alive: set[int] = set()
        self.a02: set[int] = set()
        self.touched: set[int] = set()
        self.pending: list = []
        for edge in merge.child_edges:
            self.incident.setdefault(edge.a, []).append(edge)
            self.incident.setdefault(edge.b, []).append(edge)
            self.interval[id(edge)] = [edge.lo, edge.hi, edge.lo_witness, edge.hi_witness]
            self.alive.add(id(edge))

    def fail(self, reason, sg, key, witness, notes=()):
        return self.merge.context.error(f"驗證：{reason}", sg, key, witness, notes)

    def endpoint_problem(self, edge) -> str | None:
        """S-01（與 baseline 相同的條件），只讀影子自己保存的區間與 witness。"""
        lo, hi, lo_witness, hi_witness = self.interval[id(edge)]
        return interval_problem(self.pts, edge.a, edge.b, lo, hi, lo_witness, hi_witness)

    def check_touched(self, sg, notes=()) -> None:
        """fast path 的 hit 集合必須等於影子自己的 touched 集合。"""
        fast = {id(e) for e in self.merge.child_edges if e.hit}
        if fast != self.touched:
            raise self.fail("fast path 的 hit 集合與影子 touched 集合不同", sg, None, None, notes)

    # ------------------------------------------------------------------ 每個事件

    def check_event(self, px, py, s_cur, best, hits, notes) -> None:
        """影子候選搜尋：best 與 hits 集合都必須與 fast path 相同。"""
        self.merge.counter.validation_searches += 1
        pts = self.pts
        a, b = pts[px], pts[py]
        shadow_best, shadow_hits = None, []
        for owner, is_left in ((px, True), (py, False)):
            for edge in self.incident.get(owner, ()):
                if id(edge) not in self.alive:
                    continue
                problem = self.endpoint_problem(edge)
                if problem is not None:
                    raise self.fail(f"影子：已存在的有限端點不合法（{problem}）：{edge.describe(pts)}", (px, py), s_cur, None, notes)
                lo, hi = self.interval[id(edge)][:2]
                z = edge.b if edge.a == owner else edge.a
                key = event_key(a, b, pts[z])
                if key is None:
                    continue
                if compare(lo, hi) >= 0:
                    raise self.fail(f"影子：已有狀態的上下界反向：{edge.describe(pts)}", (px, py), s_cur, None, notes)
                if compare(key, s_cur) <= 0:
                    continue
                third = py if is_left else px
                on_edge = event_key(pts[edge.a], pts[edge.b], pts[third])
                if on_edge is None or compare(lo, on_edge) > 0 or compare(on_edge, hi) > 0:
                    continue
                order = 1 if shadow_best is None else compare(shadow_best, key)
                if order > 0:
                    shadow_best, shadow_hits = key, [(edge, is_left)]
                elif order == 0:
                    shadow_hits.append((edge, is_left))
        if shadow_best is None or compare(shadow_best, best) != 0:
            raise self.fail(f"影子候選搜尋的 best {shadow_best} 與 fast path 的 {best} 不同", (px, py), best, None, notes)
        certified = [e for e, _ in shadow_hits if e.certified]
        if certified:
            raise self.fail(
                f"影子在 F1(b) 判定刪除的 edge 上看到最小候選：{certified[0].describe(pts)}", (px, py), best, None, notes
            )
        fast = {id(g.edge) for g, _ in hits}
        shadow = {id(e) for e, _ in shadow_hits}
        if fast != shadow:
            missing = [e.describe(pts) for e, _ in shadow_hits if id(e) not in fast]
            extra = [g.edge.describe(pts) for g, _ in hits if id(g.edge) not in shadow]
            raise self.fail(f"命中集合不同：fast 漏掉 {missing}，多出 {extra}", (px, py), best, None, notes)
        self.pending = shadow_hits
        self.touched.update(shadow)

    def check_ties(self, px, py, third, a_side, b_side, best, notes) -> None:
        """全子問題 incircle tie 檢查（baseline `_event_sites` 的同一演算法）。"""
        pts = self.pts
        merge = self.merge
        a, b, c = pts[px], pts[py], pts[third]
        sides = ([], [])
        for ids, sink in ((range(merge.lo, merge.mid), sides[0]), (range(merge.mid, merge.hi), sides[1])):
            for i in ids:
                if i in (px, py, third):
                    sink.append(i)
                    continue
                position = incircle(a, b, c, pts[i])
                if position > 0:
                    raise merge.context.error(
                        f"事件圓內出現更近 site {i} {pts[i]}（候選／區間不一致）", (px, py), best, third, notes
                    )
                if position == 0:
                    sink.append(i)
        if sides[0] != sorted(a_side) or sides[1] != sorted(b_side):
            raise self.fail(
                f"局部 tie 收集 A={sorted(a_side)}、B={sorted(b_side)} 與全子問題 incircle 的 A={sides[0]}、B={sides[1]} 不同",
                (px, py), best, third, notes,
            )

    def record_a02(self, edge) -> None:
        """影子判定的 A-02 dead：記錄並從影子候選集合排除。"""
        self.a02.add(id(edge))
        self.alive.discard(id(edge))

    def replay_a02(self, px, py, notes) -> None:
        """以影子自己的 hits 重播 A-02（與 baseline `_truncate` 相同的公式），再與 fast path 比較。"""
        pts = self.pts
        for edge, is_left in self.pending:
            interval = self.interval[id(edge)]
            z = py if is_left else px
            big_a, big_b = side_coefficients(pts[edge.a], pts[edge.b], pts[z])
            empty = False
            if big_b > 0:
                bound = normalize(big_a, big_b)
                if compare(bound, interval[1]) < 0:
                    interval[1], interval[3] = bound, z
            elif big_b < 0:
                bound = normalize(big_a, big_b)
                if compare(bound, interval[0]) > 0:
                    interval[0], interval[2] = bound, z
            elif big_a < 0:
                empty = True
            if empty or compare(interval[0], interval[1]) >= 0:
                self.record_a02(edge)
        for edge, _ in self.pending:
            lo, hi = self.interval[id(edge)][:2]
            if id(edge) not in self.a02 and not (_same_key(lo, edge.lo) and _same_key(hi, edge.hi)):
                raise self.fail(
                    f"命中 edge 的影子區間 [{lo!r}, {hi!r}] 與 fast path 不同：{edge.describe(pts)}", (px, py), None, None, notes
                )
        fast_a02 = {id(e) for e in self.merge.child_edges if e.a02}
        if fast_a02 != self.a02:
            raise self.fail("影子 A-02 dead 集合與 fast path 的 a02 集合不同", (px, py), None, None, notes)
        self.check_touched((px, py), notes)
        self.pending = []

    # ------------------------------------------------------------------ merge 結束

    def _closer_opposite(self, edge, lo, hi, opposite) -> bool:
        nr, dr = representative(lo, hi)
        (xa, ya), (xb, yb) = self.pts[edge.a], self.pts[edge.b]
        dx, dy = xb - xa, yb - ya
        for z in opposite:
            zx, zy = self.pts[z]
            big_a = (zx - xa) * (zx - xb) + (zy - ya) * (zy - yb)
            big_b = 2 * (dx * (zy - ya) - dy * (zx - xa))
            if big_a * dr - big_b * nr < 0:
                return True
        return False

    def final_check(self) -> None:
        merge = self.merge
        context = merge.context
        for edge in merge.child_edges:
            if id(edge) in self.alive:
                problem = self.endpoint_problem(edge)
                if problem is not None:
                    raise context.stage_error(VALIDATE_STAGE, f"驗證：影子：已存在的有限端點不合法（{problem}）", edge)
        expected = set(self.a02)
        for edges, opposite in ((merge.left_edges, range(merge.mid, merge.hi)), (merge.right_edges, range(merge.lo, merge.mid))):
            for edge in edges:
                if id(edge) in self.touched:  # 未命中與否由影子自己的完整搜尋決定，不讀 fast path 的 hit
                    continue
                lo, hi = self.interval[id(edge)][:2]
                if self._closer_opposite(edge, lo, hi, opposite):
                    expected.add(id(edge))
        for edge in merge.child_edges:
            if edge.dead != (id(edge) in expected):
                what = "fast path 刪除了代表點法保留的 edge" if edge.dead else "fast path 漏刪代表點法判定刪除的 edge"
                raise context.stage_error(VALIDATE_STAGE, f"驗證：dead 集合不一致，{what}", edge)
            if not edge.dead:
                lo, hi = self.interval[id(edge)][:2]
                if not (_same_key(lo, edge.lo) and _same_key(hi, edge.hi)):
                    raise context.stage_error(VALIDATE_STAGE, f"驗證：存活 edge 的影子區間 [{lo!r}, {hi!r}] 不同", edge)
        self.check_touched(context.lower)
        bound = 2 * (merge.counter.events + 2)
        if merge.counter.dead_link_steps > bound:
            raise context.stage_error(
                VALIDATE_STAGE, f"驗證：dead_link_steps={merge.counter.dead_link_steps} 超過 2(K+2)={bound}", merge.child_edges[0]
            )


# ---------------------------------------------------------------- §2.6 結構不變量

def _point(pts, half, at_origin: bool):
    edge = half.edge
    key = half.origin if at_origin else half.dest
    if key is NEG_INF or key is POS_INF:
        return None
    witness = half.origin_witness if at_origin else half.dest_witness
    return exact_point(pts, edge.a, edge.b, witness)


def check_structure(builder, context, edges, site_ids, *, collinear: bool) -> None:
    """手術後檢查規格 §2.6 第 1～9 項；任何違反拋出附 context 的 TopologyDiagnosticError。"""
    pts = builder.pts

    def fail(reason, edge):
        return context.stage_error(VALIDATE_STAGE, f"驗證：結構不變量（§2.6）：{reason}", edge)

    live = {id(e) for e in edges}
    by_owner: dict[int, list] = {}
    for edge in edges:
        if edge.dead:
            raise fail("快照清單含 dead edge", edge)
        problem = interval_problem(pts, edge.a, edge.b, edge.lo, edge.hi, edge.lo_witness, edge.hi_witness)
        if compare(edge.lo, edge.hi) >= 0 or problem is not None:
            raise fail(f"區間或端點 witness 不合法（{problem}）", edge)
        for h in (edge.h_a, edge.h_b):
            by_owner.setdefault(h.owner, []).append(h)
            t = h.twin
            if t.twin is not h or t.owner == h.owner or t.edge is not h.edge:
                raise fail("twin 不一致", edge)
            if {h.owner, t.owner} != {edge.a, edge.b} or h.forward != (h.owner == edge.a):
                raise fail("owner 與 canonical a、b 或 forward 不一致", edge)
            for other in (h.next, h.prev, h.twin):
                if id(other.edge) not in live:
                    raise fail("next／prev／twin 指向不在本子問題清單（orphan 或 dead）的 edge", edge)
            if h.next.prev is not h or h.next.owner != h.owner:
                raise fail("next／prev 不一致或跨 owner", edge)
            dest = _point(pts, h, False)
            origin_next = _point(pts, h.next, True)
            if dest is None:
                if not h.dest_at_infinity() or not h.next.origin_at_infinity():
                    raise fail("dest 在無限遠，但下一條的 origin 不在無限遠", edge)
            elif origin_next is None or dest != origin_next:
                raise fail(f"端點不相接：dest {dest}、下一條的 origin {origin_next}", edge)
    max_gaps = 2 if collinear else 1
    for site in site_ids:
        halves = by_owner.get(site, [])
        cell = builder.cells[site]
        if not halves:
            if len(site_ids) > 1:
                raise context.stage_error(VALIDATE_STAGE, f"驗證：site {site} 的 cell 沒有 half-edge", edges[0])
            continue
        start, h, steps = halves[0], halves[0].next, 1
        while h is not start:
            h, steps = h.next, steps + 1
            if steps > len(halves):
                break
        if steps != len(halves):
            raise fail(f"site {site} 的 cell 不是單一循環（循環長度 {steps}、half-edge {len(halves)}）", start.edge)
        outs = {id(x) for x in halves if x.dest_at_infinity()}
        ins = {id(x) for x in halves if x.origin_at_infinity()}
        if len(outs) > max_gaps or len(outs) != len(ins):
            raise fail(f"site {site} 的缺口數不符第 2.4 節（dest=∞ {len(outs)}、origin=∞ {len(ins)}）", start.edge)
        if outs != {id(x) for x in cell.gap_out} or ins != {id(x) for x in cell.gap_in}:
            raise fail(f"site {site} 的 gap_out／gap_in 記錄與實際無限端 half-edge 不符", start.edge)
    visited: set[int] = set()
    for owner_halves in by_owner.values():
        for h in owner_halves:
            if id(h) in visited or h.origin_at_infinity():
                continue
            v = _point(pts, h, True)
            x, y, w = v
            g, distances = h, set()
            for _ in range(2 * len(edges) + 1):
                visited.add(id(g))
                px, py = pts[g.owner]
                distances.add((w * px - x) ** 2 + (w * py - y) ** 2)
                g = g.twin.next
                if g is h:
                    break
            else:
                raise fail(f"繞頂點 {v} 旋轉沒有回到起點", h.edge)
            if len(distances) != 1:
                raise fail(f"繞頂點 {v} 旋轉經過的 owner 與該頂點不等距", h.edge)
