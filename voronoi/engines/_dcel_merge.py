# Copyright (c) 2026 NitanCos
# NSYSU Design and Analysis of Algorithms — Term Project: Voronoi Diagram (Divide-and-Conquer)

"""dcel engine 的非共線 merge（規格 v1.2 §4～§8、§9.1）。

- 每側一個游標，沿 live ring 掃描 active cell 的邊界（左側 scan_next、右側 scan_prev）；`classify` 的三分法：
  (a) 命中（判定與 baseline `_next_event` 相同）、(b) 嚴格負側（§6.6）→ 判定刪除並前進、(c) 停止。
- 事件：取兩側候選的最小 key；命中收集只檢查候選的拓撲 {prev, self, next}（§8.5 第 4 步）；
  局部 tie（§7）：無命中 {P}、edge 內部 {P, z}、原 child 頂點 → 繞頂點旋轉。新 SG 與 baseline 完全相同的
  `sorted` 加 `convex_hull`／`bridges` 呼叫。入口錨點在截斷前以原拓撲取得；A-02 批次截斷與 baseline 相同。
- 刪除集合 = F1(b) 判定刪除 ∪ A-02 截成空或單點；不做 flood、不做代表點刪除（代表點只用於驗證模式）。
- 診斷：A-03 第 8 款可由局部狀態判定的條件照舊拋出，訊息沿用 `baseline._Context`；另外 Lemma E 違反
  （某側命中與 owner 改變不一致，規格 §6.4）在 fast mode 也拋出（實作層級新增，學生核准）。
"""

from math import gcd

from voronoi.engines._dcel_struct import begin_ring, kill, live_next, live_prev, strip_entry_direction
from voronoi.exact import (
    NEG_INF,
    POS_INF,
    circumcenter,
    compare,
    event_key,
    normalize,
    side_coefficients,
    side_sign,
)
from voronoi.hull import bridges, convex_hull
from voronoi.model import TopologyDiagnosticError

LEFT, RIGHT = 0, 1


def endpoint_problem(pts, a: int, b: int, key, witness) -> str | None:
    """S-01（與 baseline `_endpoint_problem` 相同的條件）：有限端點 key 須 D>0，witness 能精確重建同一 key。"""
    if key is NEG_INF or key is POS_INF:
        return None
    if key[1] <= 0:
        return f"key {key!r} 的分母 D≤0"
    if not isinstance(witness, int) or not 0 <= witness < len(pts) or witness in (a, b):
        return f"key {key!r} 的 witness {witness!r} 不是 owners ({a},{b}) 以外的合法 site index"
    rebuilt = event_key(pts[a], pts[b], pts[witness])
    if rebuilt is None:
        return f"key {key!r} 的 witness {witness} {pts[witness]} 與 owners 共線（D=0）"
    if compare(rebuilt, key) != 0:
        return f"witness {witness} 重建的 key {rebuilt!r} 與已存 key {key!r} 不相等"
    return None


def interval_problem(pts, a, b, lo, hi, lo_witness, hi_witness) -> str | None:
    for name, key, witness in (("下端點", lo, lo_witness), ("上端點", hi, hi_witness)):
        problem = endpoint_problem(pts, a, b, key, witness)
        if problem is not None:
            return f"{name}：{problem}"
    return None


def exact_point(pts, a: int, b: int, c: int) -> tuple[int, int, int]:
    """三個 site 的精確外心，正規化為 W>0 並以 gcd 約分（§9.4.1）。"""
    x, y, w = circumcenter(pts[a], pts[b], pts[c])
    if w < 0:
        x, y, w = -x, -y, -w
    g = gcd(gcd(x, y), w)
    return x // g, y // g, w // g


class _Event:
    __slots__ = ("q", "hits", "rotations")

    def __init__(self, q, hits, rotations) -> None:
        self.q = q
        self.hits = hits
        self.rotations = rotations


class _Merge:
    """一次非共線 merge 的工作狀態；HP 迴圈期間只讀拓撲鏈接，手術在迴圈之後（§9.4）。"""

    def __init__(self, builder, context, lo, mid, hi, left_edges, right_edges, counter) -> None:
        self.builder = builder
        self.pts = builder.pts
        self.cells = builder.cells
        self.context = context
        self.lo, self.mid, self.hi = lo, mid, hi
        self.left_edges, self.right_edges = left_edges, right_edges
        self.child_edges = left_edges + right_edges
        self.counter = counter
        self.validate = builder.validate
        self.shadow = None
        self.cursor = [None, None]

    # ------------------------------------------------------------------ 入口

    def run(self):
        from voronoi.engines._dcel_surgery import build_hp_edges

        for edge in self.child_edges:
            edge.reset_merge_state()
        begin_ring([h for e in self.child_edges for h in (e.h_a, e.h_b)])
        if self.validate:
            from voronoi.engines._dcel_validate import _Shadow

            self.shadow = _Shadow(self)
        upper = self.context.upper
        self.cursor = [self.initial_cursor(upper[0], LEFT, upper), self.initial_cursor(upper[1], RIGHT, upper)]
        segments, events = self.hp_loop()
        if self.shadow is not None:
            self.shadow.final_check()
        hp_edges = build_hp_edges(self, segments, events)
        if self.validate:
            from voronoi.engines._dcel_validate import check_structure

            live = [e for e in self.child_edges if not e.dead] + hp_edges
            check_structure(self.builder, self.context, live, range(self.lo, self.hi), collinear=False)
        return hp_edges

    # ------------------------------------------------------------------ 初始游標（§8.4）

    def _travel(self, h) -> tuple[int, int]:
        (xa, ya), (xb, yb) = self.pts[h.edge.a], self.pts[h.edge.b]
        w = (-(yb - ya), xb - xa)
        return w if h.forward else (-w[0], -w[1])

    def initial_cursor(self, site, side, sg):
        cell = self.cells[site]
        if cell.live_count == 0:
            return None  # 單一 site：沒有 half-edge
        outs, ins = cell.gap_out, cell.gap_in
        if len(outs) == 1 and len(ins) == 1:
            return ins[0] if side == LEFT else outs[0]
        if len(outs) == 2 and len(ins) == 2:
            neighbors = sorted(h.twin.owner for h in outs)
            try:
                d = strip_entry_direction(self.pts, sg[0], sg[1], site, neighbors)
            except TopologyDiagnosticError as error:
                raise self.context.error(str(error), sg, NEG_INF, None) from None
            for h in outs:
                t = self._travel(h)
                if t[0] * d[1] - t[1] * d[0] == 0 and t[0] * d[0] + t[1] * d[1] > 0:
                    return h.next if side == LEFT else h
            raise self.context.error(f"帶狀 cell 的缺口選擇不一致：找不到方向 {d} 的缺口", sg, NEG_INF, None)
        raise self.context.error(
            f"upper bridge site {site} 的 cell 缺口記錄不合法（gap_out {len(outs)}、gap_in {len(ins)}）", sg, NEG_INF, None
        )

    # ------------------------------------------------------------------ 判定（§4、§6.6）

    def hit_key(self, g, side, px, py, s_cur, cur_witness, notes):
        """與 baseline `_next_event` 相同的命中判定；命中回傳事件 key，否則 None。"""
        pts, edge = self.pts, g.edge
        # S-01：讀取候選區間前，先確認已存在的有限端點 witness 可精確重建。
        problem = interval_problem(pts, edge.a, edge.b, edge.lo, edge.hi, edge.lo_witness, edge.hi_witness)
        if problem is not None:
            raise self.context.error(
                f"已存在的有限端點不合法（{problem}）：{edge.describe(pts)}", (px, py), s_cur, cur_witness, notes
            )
        z = g.twin.owner
        key = event_key(pts[px], pts[py], pts[z])
        if key is None:
            notes.append((edge.a, edge.b, edge.lo, edge.hi, "平行（D=0）略過", None, None))
            return None
        if compare(edge.lo, edge.hi) >= 0:
            raise self.context.error(f"已有狀態的上下界反向：{edge.describe(pts)}", (px, py), s_cur, cur_witness, notes)
        if compare(key, s_cur) <= 0:
            notes.append((edge.a, edge.b, edge.lo, edge.hi, "s 不大於 s_cur，排除", key, None))
            return None
        third = py if side == LEFT else px
        on_edge = event_key(pts[edge.a], pts[edge.b], pts[third])
        if on_edge is None:
            raise self.context.error(
                f"有限事件在 edge 上沒有合法 witness：{edge.describe(pts)}", (px, py), key, third, notes
            )
        if compare(edge.lo, on_edge) > 0 or compare(on_edge, edge.hi) > 0:
            notes.append((edge.a, edge.b, edge.lo, edge.hi, "交點不在 edge 閉區間內，排除", key, on_edge))
            return None
        notes.append((edge.a, edge.b, edge.lo, edge.hi, "命中", key, on_edge))
        return key

    def strictly_negative(self, edge, opposite) -> bool:
        """§6.6：區間內每一點都嚴格比 owners 更接近 opposite；端點值 0 不判定刪除。"""
        big_a, big_b = side_coefficients(self.pts[edge.a], self.pts[edge.b], self.pts[opposite])
        if big_b > 0:
            return edge.lo is not NEG_INF and side_sign(big_a, big_b, edge.lo) < 0
        if big_b < 0:
            return edge.hi is not POS_INF and side_sign(big_a, big_b, edge.hi) < 0
        return big_a < 0

    def classify(self, side, px, py, s_cur, cur_witness, notes, terminal=False):
        """§8.2 單側判定：回傳 (key, half-edge) 或 None；游標停在 (a)／(c) 的 edge。"""
        c = self.cursor[side]
        opposite = py if side == LEFT else px
        counter = self.counter
        while c is not None:
            counter.edges_examined += 1
            key = self.hit_key(c, side, px, py, s_cur, cur_witness, notes)
            if key is not None:
                self.cursor[side] = c
                return key, c
            if self.strictly_negative(c.edge, opposite):
                if self.validate and c.edge.hit:
                    raise self.context.error(
                        f"驗證：F1(b) 判定刪除了本次 merge 命中過的 edge：{c.edge.describe(self.pts)}",
                        (px, py), s_cur, cur_witness, notes,
                    )
                notes.append((c.edge.a, c.edge.b, c.edge.lo, c.edge.hi, "F1(b) 嚴格負側，判定刪除", None, None))
                c.edge.certified = True
                kill(c.edge)
                counter.certified += 1
                if terminal:
                    counter.terminal_certified += 1
                c = live_next(c, counter) if side == LEFT else live_prev(c, counter)
                continue
            self.cursor[side] = c
            return None
        self.cursor[side] = None
        return None

    # ------------------------------------------------------------------ 事件（§7、§8.5）

    def collect_hits(self, sides, found, best, px, py, s_cur, cur_witness, notes):
        """候選 half-edge 的拓撲 {prev, self, next} 中，命中且 key 等於 best 的活 half-edge。"""
        hits, seen = [], []  # 每側至多 3 條，以身份去重
        for side in sides:
            h = found[side][1]
            for g in (h.prev, h, h.next):
                if g.edge.dead or any(g.edge is e for e in seen):
                    continue
                self.counter.hit_neighbor_checks += 1
                key = self.hit_key(g, side, px, py, s_cur, cur_witness, notes)
                if key is not None and compare(key, best) == 0:
                    hits.append((g, side))
                    seen.append(g.edge)
        return hits

    def tie(self, side, hits, px, py, best, notes):
        """§7：回傳 (本側等距 site，由小到大；頂點旋轉得到的 outgoing half-edge 清單)。"""
        owner = px if side == LEFT else py
        side_hits = [g for g, s in hits if s == side]
        if not side_hits:
            return [owner], []
        pts = self.pts
        third = py if side == LEFT else px
        start = None
        for g in side_hits:
            edge = g.edge
            on_edge = event_key(pts[edge.a], pts[edge.b], pts[third])
            if compare(on_edge, g.orig_origin) == 0:
                start = g
                break
            if compare(on_edge, g.orig_dest) == 0:
                start = g.next
                break
        if start is None:
            if len(side_hits) != 1:
                raise self.context.error(
                    f"同側有 {len(side_hits)} 條命中 edge，事件點卻不是原 child 頂點", (px, py), best, None, notes
                )
            return sorted((owner, side_hits[0].twin.owner)), []
        rotation, h = [], start
        limit = 2 * len(self.child_edges) + 1
        while True:
            rotation.append(h)
            self.counter.tie_rotation_steps += 1
            h = h.twin.next
            if h is start:
                break
            if len(rotation) > limit:
                raise self.context.error("繞原 child 頂點旋轉沒有回到起點", (px, py), best, None, notes)
        owners = sorted(g.owner for g in rotation)
        if any(a == b for a, b in zip(owners, owners[1:])):
            raise self.context.error(f"繞原 child 頂點旋轉時 owner 重複：{owners}", (px, py), best, None, notes)
        if owner not in owners:
            raise self.context.error(
                f"頂點旋轉的 owner {owners} 不含目前 owner {owner}", (px, py), best, None, notes
            )
        return owners, rotation

    def anchor(self, side, hits, rotation, old_owner, new_owner, sg, best, notes):
        """§6.5、§8.5 第 6 步：owner 改變的一側，在截斷前以原拓撲取得入口錨點。"""
        side_hits = [g for g, s in hits if s == side]
        name = "左" if side == LEFT else "右"
        if new_owner == old_owner:
            if side_hits:
                raise self.context.error(f"Lemma E 違反：{name}側有命中但 owner 未改變（規格 §6.4）", sg, best, None, notes)
            return None
        if not side_hits:
            raise self.context.error(f"Lemma E 違反：{name}側 owner 改變但沒有命中（規格 §6.4）", sg, best, None, notes)
        if rotation:
            g0 = next((h for h in rotation if h.owner == new_owner), None)
            if g0 is None:
                raise self.context.error(f"頂點入口找不到新 owner {new_owner} 的 half-edge", sg, best, None, notes)
            return "vertex", (g0 if side == LEFT else g0.prev)
        h_prime = side_hits[0].twin
        if h_prime.owner != new_owner:
            raise self.context.error(
                f"edge 入口的另一個 owner {h_prime.owner} 不是新 owner {new_owner}", sg, best, None, notes
            )
        return "edge", h_prime

    def edge_entry_cursor(self, anchor, side):
        """§6.5 edge 入口：新游標為 live_next(h′)（右側 live_prev）；h′ 唯一活著時就是它自己。"""
        return live_next(anchor, self.counter) if side == LEFT else live_prev(anchor, self.counter)

    def vertex_entry_cursor(self, anchor, side):
        """§6.5 頂點入口：新游標為 live_next(g0)（右側 live_prev(incoming)）。"""
        return live_next(anchor, self.counter) if side == LEFT else live_prev(anchor, self.counter)

    def vertex_port_candidates(self, rotation):
        """§9.4.1：頂點事件的 ports 候選＝旋轉得到的每條 outgoing half-edge 與其 twin。"""
        return list(rotation) + [h.twin for h in rotation]

    def truncate(self, edge, z) -> None:
        """A-02：Δ_z(s)=A_z−B_z·s ≥ 0 與既有閉區間取交集；與 baseline `_truncate` 相同的公式。"""
        edge.save_orig()
        edge.hit = True
        big_a, big_b = side_coefficients(self.pts[edge.a], self.pts[edge.b], self.pts[z])
        empty = False
        if big_b > 0:
            bound = normalize(big_a, big_b)
            if compare(bound, edge.hi) < 0:
                edge.hi, edge.hi_witness = bound, z
        elif big_b < 0:
            bound = normalize(big_a, big_b)
            if compare(bound, edge.lo) > 0:
                edge.lo, edge.lo_witness = bound, z
        elif big_a < 0:
            empty = True
        edge.public = None
        if empty or compare(edge.lo, edge.hi) >= 0:
            edge.a02 = True
            kill(edge)
            self.counter.a02_deleted += 1

    def append_segment(self, segments, segment, notes=()) -> None:
        px, py, s0, s1, w0, w1 = segment
        problem = interval_problem(self.pts, px, py, s0, s1, w0, w1)
        if problem is not None:
            raise self.context.error(f"HP 片段端點不合法：{problem}", (px, py), s1, w1, notes)
        segments.append(segment)

    # ------------------------------------------------------------------ HP 迴圈（§8.5、§8.7）

    def hp_loop(self):
        pts, context, counter = self.pts, self.context, self.counter
        upper, lower = context.upper, context.lower
        px, py = upper
        s_cur, cur_witness = NEG_INF, None
        # 重複 SG 診斷（A-03 第 8 款，與 baseline 相同）：Python set 查詢為期望 O(1)，合計期望 O(K)。
        seen = {upper}
        limit = 4 * (self.hi - self.lo) + 10
        segments, events = [], []
        iterations = 0
        while True:
            iterations += 1
            if iterations > limit:
                raise context.error(f"HP 迴圈超過 4|S|+10={limit} 次", (px, py), s_cur, cur_witness)
            notes: list = []
            if (px, py) == lower:
                for side in (LEFT, RIGHT):
                    if self.classify(side, px, py, s_cur, cur_witness, notes, terminal=True) is not None:
                        raise context.error("終端掃描出現命中：lower bridge 之後還有有限事件", (px, py), s_cur, cur_witness, notes)
                self.append_segment(segments, (px, py, s_cur, POS_INF, cur_witness, None))
                break
            found = [self.classify(side, px, py, s_cur, cur_witness, notes) for side in (LEFT, RIGHT)]
            keys = [f[0] for f in found if f is not None]
            if not keys:
                raise context.error("非終端 pair 無有效前進候選", (px, py), s_cur, cur_witness, notes)
            best = keys[0] if len(keys) == 1 or compare(keys[0], keys[1]) <= 0 else keys[1]
            sides = [s for s in (LEFT, RIGHT) if found[s] is not None and compare(found[s][0], best) == 0]
            hits = self.collect_hits(sides, found, best, px, py, s_cur, cur_witness, notes)
            event_third = hits[0][0].twin.owner
            if self.shadow is not None:
                self.shadow.check_event(px, py, s_cur, best, hits, notes)
            a_side, rotation_left = self.tie(LEFT, hits, px, py, best, notes)
            b_side, rotation_right = self.tie(RIGHT, hits, px, py, best, notes)
            if self.shadow is not None:
                self.shadow.check_ties(px, py, event_third, a_side, b_side, best, notes)
            ring = sorted(a_side + b_side)
            counter.tie_bridge_points += len(ring)
            _, new_sg = bridges(pts, sorted(a_side), sorted(b_side), convex_hull(pts, ring))
            if new_sg == (px, py):
                raise context.error("同事件批次處理後未能形成有效新 SG", (px, py), best, event_third, notes)
            if new_sg in seen:
                raise context.error(f"重複相同 SG {new_sg} 而未前進", (px, py), best, event_third, notes)
            seen.add(new_sg)
            anchors = [
                self.anchor(LEFT, hits, rotation_left, px, new_sg[0], (px, py), best, notes),
                self.anchor(RIGHT, hits, rotation_right, py, new_sg[1], (px, py), best, notes),
            ]
            # A-02：全部命中收集完才批次截斷（左 edge 的 z 為舊 Py，右 edge 為舊 Px）。
            for g, side in hits:
                self.truncate(g.edge, py if side == LEFT else px)
            counter.hits += len(hits)
            if self.shadow is not None:
                self.shadow.replay_a02(px, py, notes)
            self.append_segment(segments, (px, py, s_cur, best, cur_witness, event_third), notes)
            events.append(_Event(exact_point(pts, px, py, event_third), [g for g, _ in hits], rotation_left + rotation_right))
            # A-01：以新 pair 以外最小全域 index 的第三點重建新線 s_cur，並交叉驗證其他第三點。
            thirds = [i for i in ring if i not in new_sg]
            if not thirds:
                raise context.error("事件沒有合法 witness", new_sg, best, event_third, notes)
            witness = thirds[0]
            new_key = event_key(pts[new_sg[0]], pts[new_sg[1]], pts[witness])
            if new_key is None:
                raise context.error(f"新線的事件 witness {witness} 與新 pair 共線（D=0）", new_sg, best, witness, notes)
            for other in thirds[1:]:
                other_key = event_key(pts[new_sg[0]], pts[new_sg[1]], pts[other])
                if other_key is None or compare(other_key, new_key) != 0:
                    raise context.error(
                        f"重新換線後不是同一精確事件：witness {witness} key {new_key}，site {other} key {other_key}",
                        new_sg, best, witness, notes,
                    )
            context.last_event = ((px, py), best, event_third, new_sg, new_key, witness)
            for side in (LEFT, RIGHT):
                if anchors[side] is None:
                    continue
                kind, h = anchors[side]
                if self.validate:
                    if kind == "vertex" and not h.edge.dead:
                        raise context.error("驗證：頂點入口的 g0 沒有被 A-02 刪除", new_sg, best, witness, notes)
                    if kind == "edge" and h.edge.dead:
                        raise context.error("驗證：edge 入口的 h′ 已 dead", new_sg, best, witness, notes)
                if kind == "edge":
                    self.cursor[side] = self.edge_entry_cursor(h, side)
                else:
                    self.cursor[side] = self.vertex_entry_cursor(h, side)
            px, py = new_sg
            s_cur, cur_witness = new_key, witness
        counter.events = len(segments) - 1
        return segments, events
