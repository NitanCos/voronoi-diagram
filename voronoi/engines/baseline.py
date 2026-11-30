# Copyright (c) 2026 NitanCos
# NSYSU Design and Analysis of Algorithms — Term Project: Voronoi Diagram (Divide-and-Conquer)

"""Phase 1 baseline：Divide-and-Conquer Voronoi diagram（原規格第 4 節、AMENDMENTS A-01～A-05）。

模組層級 `iter_construct(points)`／`construct(points)` 符合 `voronoi.model.Engine`。

- 入口驗證 [0,600] 整數值域（A-03 第 1 款），去重後 lexical 排序一次；遞迴 [lo, hi)
  以 mid=(lo+hi)//2 對半，只有單點 base case；空輸入直接回傳空結果（A-05）。
- D-02：遞迴以 `yield from` 串接；每次 merge 在左右子問題完成後先 yield BeforeMerge，
  generator 真正暫停，之後才計算 HP 與刪除，再 yield AfterMerge。暫停／續跑使用同一份
  engine 私有精確狀態，不從公開 float 快照還原。
- 拓撲判定全部使用 `voronoi.exact` 的 Python int 精確計算（A-03）；不使用 EPS，也不讀回
  公開 float t。float 只出現在公開 Edge 的轉接（A-03 第 6 款）。
- 私有 edge：canonical owners a<b、平分線 m + s·w、端點 key (N, D)（D>0）或 ±∞ sentinel、
  端點 witness；site→incident edge 索引只在 engine 內部（F1）。
- 診斷（A-03 第 8 款）：HP 候選讀取、HP 片段寫入、4.6 代表點計算前，以 witness 精確重建
  有限端點 key 驗證（S-01）；HP 迴圈後的代表點刪除與公開轉接錯誤也附 merge context 與
  階段標示（S-02）。合法狀態下每次檢查 O(1)，不改變複雜度。

已知複雜度（baseline，Phase 2 才改良）：每次 merge 以 Andrew monotone chain 重算 hull；
HP 每個事件以 incircle 掃描子問題全部 site 收齊 A／B；4.6 代表點刪除對每條未被 HP 交到的
edge 測試對側全部 site，每次 merge O(n²)。因此整體**不是** O(n log n)。
"""

from collections.abc import Sequence
from math import hypot, isfinite, inf

from voronoi.exact import (
    NEG_INF,
    POS_INF,
    IntPoint,
    Key,
    compare,
    event_key,
    incircle,
    normalize,
    representative,
    side_coefficients,
)
from voronoi.hull import bridges, convex_hull
from voronoi.model import (
    AfterMerge,
    BeforeMerge,
    Construction,
    Edge,
    InputDomainError,
    Point,
    SplitPosition,
    TopologyDiagnosticError,
    VoronoiDiagram,
    VoronoiResult,
)

CANVAS_LIMIT = 600
# 診斷訊息的階段標示（A-03 第 8 款、S-02）。
HP_LOOP_STAGE = "HP 建構"
DELETION_STAGE = "4.6 代表點刪除"
HP_STAGE = "HP 公開轉接"
SNAPSHOT_STAGE = "merge 後 VD 快照轉接"


class _PrivateEdge:
    """engine 私有的精確 edge；lo／hi 為 key 或 sentinel，witness 為產生端點的第三 site。"""

    __slots__ = ("a", "b", "lo", "hi", "lo_witness", "hi_witness", "touched", "public")

    def __init__(self, a: int, b: int, lo: Key, hi: Key, lo_witness=None, hi_witness=None) -> None:
        self.a, self.b = a, b
        self.lo, self.hi = lo, hi
        self.lo_witness, self.hi_witness = lo_witness, hi_witness
        self.touched = False
        self.public: Edge | None = None

    def describe(self, points: Sequence[IntPoint]) -> str:
        return (
            f"edge ({self.a},{self.b}) {points[self.a]}–{points[self.b]} "
            f"s∈[{self.lo!r}, {self.hi!r}] witness ({self.lo_witness}, {self.hi_witness})"
        )


def _validate(points: Sequence) -> list[IntPoint]:
    """A-03 第 1 款：非有限、非整數或超出 [0,600] 拋 InputDomainError；整數值 float 轉 int。"""
    result: list[IntPoint] = []
    for index, point in enumerate(points):
        try:
            x, y = point
        except (TypeError, ValueError):
            raise InputDomainError(f"第 {index} 個輸入點 {point!r} 不是 (x, y) 座標") from None
        coords = []
        for value in (x, y):
            reason = None
            if isinstance(value, bool) or not isinstance(value, (int, float)):
                reason = "不是數值"
            elif isinstance(value, float) and not isfinite(value):
                reason = "不是有限值"
            elif isinstance(value, float) and not value.is_integer():
                reason = "不是整數值"
            elif not 0 <= value <= CANVAS_LIMIT:
                reason = f"超出 [0,{CANVAS_LIMIT}]"
            if reason is not None:
                raise InputDomainError(
                    f"第 {index} 個輸入點 {point!r} 的座標 {value!r} {reason}；"
                    "建構入口只接受 [0,600] 的整數值（AMENDMENTS A-03 第 1 款）"
                )
            coords.append(int(value))
        result.append((coords[0], coords[1]))
    return result


def _scaled(key: Key, length: float) -> float:
    """公開 t=(N/D)·L；sentinel 依自身正負轉 ±inf（放錯端仍交由區間次序檢查拒絕）。"""
    if key is NEG_INF:
        return -inf
    if key is POS_INF:
        return inf
    return key[0] / key[1] * length


class _Builder:
    """單次建構的私有精確狀態；每個 generator 各有一份，不共享。"""

    def __init__(self, ints: tuple[IntPoint, ...]) -> None:
        self.pts = ints
        self.public_points: tuple[Point, ...] = tuple((float(x), float(y)) for x, y in ints)
        self.edges: dict[int, _PrivateEdge] = {}
        self.incident: list[set[int]] = [set() for _ in ints]
        self.next_id = 0

    # ------------------------------------------------------------------ 私有狀態

    def _add_edge(self, edge: _PrivateEdge) -> int:
        eid = self.next_id
        self.next_id += 1
        self.edges[eid] = edge
        self.incident[edge.a].add(eid)
        self.incident[edge.b].add(eid)
        return eid

    def _remove_edge(self, eid: int) -> None:
        edge = self.edges.pop(eid)
        self.incident[edge.a].discard(eid)
        self.incident[edge.b].discard(eid)

    def _endpoint_problem(self, a: int, b: int, key: Key, witness) -> str | None:
        """A-03 第 8 款：有限端點 key 須 D>0，且 witness 能精確重建同一 key；sentinel 不檢查。

        witness 須為 owners a、b 以外的合法全域 index，event_key 非 None（不共線），
        並與已存 key 以交叉相乘精確相等；不使用 float 殘差。回傳失敗原因，合法時為 None。
        """
        if key is NEG_INF or key is POS_INF:
            return None
        if key[1] <= 0:
            return f"key {key!r} 的分母 D≤0"
        if not isinstance(witness, int) or not 0 <= witness < len(self.pts) or witness in (a, b):
            return f"key {key!r} 的 witness {witness!r} 不是 owners ({a},{b}) 以外的合法 site index"
        rebuilt = event_key(self.pts[a], self.pts[b], self.pts[witness])
        if rebuilt is None:
            return f"key {key!r} 的 witness {witness} {self.pts[witness]} 與 owners 共線（D=0）"
        if compare(rebuilt, key) != 0:
            return f"witness {witness} 重建的 key {rebuilt!r} 與已存 key {key!r} 不相等"
        return None

    def _interval_problem(self, a: int, b: int, lo: Key, hi: Key, lo_witness, hi_witness) -> str | None:
        """依序檢查下、上端點；回傳第一個失敗原因。"""
        for name, key, witness in (("下端點", lo, lo_witness), ("上端點", hi, hi_witness)):
            problem = self._endpoint_problem(a, b, key, witness)
            if problem is not None:
                return f"{name}：{problem}"
        return None

    def _edge_problem(self, edge: _PrivateEdge) -> str | None:
        return self._interval_problem(edge.a, edge.b, edge.lo, edge.hi, edge.lo_witness, edge.hi_witness)

    def _public(self, edge: _PrivateEdge, context: "_Context", stage: str) -> Edge:
        """A-03 第 6 款：L=|w|、u=w/L、t=(N/D)·L、sentinel→±inf；F2 方向不反轉。

        轉接失敗以 context 附上本次 merge 的狀態與所屬階段（S-02）；檢查條件不放寬。
        """
        if edge.public is None:
            (xa, ya), (xb, yb) = self.pts[edge.a], self.pts[edge.b]
            wx, wy = -(yb - ya), xb - xa
            length = hypot(wx, wy)
            t0, t1 = _scaled(edge.lo, length), _scaled(edge.hi, length)
            if t0 != t0 or t1 != t1 or not t0 < t1 or t0 == inf or t1 == -inf:
                raise context.stage_error(
                    stage, f"公開轉接結果非有限或破壞區間次序：t=[{t0!r}, {t1!r}]", edge
                )
            edge.public = Edge(
                edge.a, edge.b, ((xa + xb) / 2, (ya + yb) / 2), (wx / length, wy / length), t0, t1
            )
        return edge.public

    def snapshot(self, lo: int, hi: int, eids, hull: tuple[int, ...], context: "_Context") -> VoronoiDiagram:
        edges = sorted(
            (self._public(self.edges[eid], context, SNAPSHOT_STAGE) for eid in eids),
            key=lambda e: (e.site_a, e.site_b),
        )
        return VoronoiDiagram(self.public_points, tuple(range(lo, hi)), tuple(edges), hull)

    # ------------------------------------------------------------------ D&C

    def solve(self, lo: int, hi: int, depth: int):
        """回傳 (快照, 本子問題 edge id 集合)；單點為 base case（4.1 第 3 點）。"""
        if hi - lo == 1:
            return VoronoiDiagram(self.public_points, (lo,), (), (lo,)), set()
        mid = (lo + hi) // 2
        left, left_eids = yield from self.solve(lo, mid, depth + 1)
        right, right_eids = yield from self.solve(mid, hi, depth + 1)
        # D-02：merge 計算之前暫停。
        yield BeforeMerge(depth, left, right, SplitPosition(mid - 1, mid))
        hull, eids, hp_eids, context = self.merge(lo, mid, hi, left_eids, right_eids)
        # 先轉 HP，使 HP edge 的轉接錯誤標示為 HP 階段；結果與轉接順序無關（public cache）。
        hp = tuple(self._public(self.edges[eid], context, HP_STAGE) for eid in hp_eids)
        diagram = self.snapshot(lo, hi, eids, hull, context)
        yield AfterMerge(depth, hp, diagram)
        return diagram, eids

    # ------------------------------------------------------------------ merge

    def merge(self, lo: int, mid: int, hi: int, left_eids: set[int], right_eids: set[int]):
        pts = self.pts
        site_ids = range(lo, hi)
        left_ids, right_ids = range(lo, mid), range(mid, hi)
        hull = convex_hull(pts, site_ids)
        upper, lower = bridges(pts, left_ids, right_ids, hull)
        context = _Context(self, lo, mid, hi, upper, lower)

        segments: list[tuple[int, int, Key, Key, int | None, int | None]] = []
        touched: list[_PrivateEdge] = []
        px, py = upper
        s_cur: Key = NEG_INF
        cur_witness: int | None = None
        seen = {upper}
        limit = 4 * (hi - lo) + 10
        iterations = 0
        while True:
            iterations += 1
            if iterations > limit:
                raise context.error(f"HP 迴圈超過 4|S|+10={limit} 次", (px, py), s_cur, cur_witness)
            # A-01：每輪入口先比較 SG 與 lower bridge；初始 upper=lower 時即為完整直線。
            if (px, py) == lower:
                self._append_segment(context, segments, (px, py, s_cur, POS_INF, cur_witness, None))
                break
            best, hits, notes = self._next_event(context, px, py, s_cur, cur_witness)
            if best is None:
                raise context.error(
                    "非終端 pair 無有效前進候選", (px, py), s_cur, cur_witness, notes
                )
            event_third = hits[0][1]
            a_side, b_side = self._event_sites(context, px, py, event_third, left_ids, right_ids, best, notes)

            # A-02：所有命中收集完才批次截斷（z 為舊 Py／舊 Px），保留 Δ_z ≥ 0 的閉包。
            for eid, _, is_left in hits:
                edge = self.edges[eid]
                z = py if is_left else px
                self._truncate(context, eid, edge, z, (px, py), best, notes)
                if eid in self.edges:
                    edge.touched = True
                    touched.append(edge)
                else:
                    (left_eids if is_left else right_eids).discard(eid)

            self._append_segment(context, segments, (px, py, s_cur, best, cur_witness, event_third), notes)

            # 4.5 第 4 點：新 SG 為 A∪B 的 lower bridge（4.4 定義）。
            ring = sorted(a_side + b_side)
            _, new_sg = bridges(pts, sorted(a_side), sorted(b_side), convex_hull(pts, ring))
            if new_sg == (px, py):
                raise context.error("同事件批次處理後未能形成有效新 SG", (px, py), best, event_third, notes)
            if new_sg in seen:
                raise context.error(
                    f"重複相同 SG {new_sg} 而未前進", (px, py), best, event_third, notes
                )
            seen.add(new_sg)
            # A-01：以新 pair 以外最小全域 index 的第三點重建新線 s_cur，並交叉驗證其他第三點。
            thirds = [i for i in ring if i not in new_sg]
            if not thirds:
                raise context.error("事件沒有合法 witness", new_sg, best, event_third, notes)
            witness = thirds[0]
            new_key = event_key(pts[new_sg[0]], pts[new_sg[1]], pts[witness])
            if new_key is None:
                raise context.error(
                    f"新線的事件 witness {witness} 與新 pair 共線（D=0）", new_sg, best, witness, notes
                )
            for other in thirds[1:]:
                other_key = event_key(pts[new_sg[0]], pts[new_sg[1]], pts[other])
                if other_key is None or compare(other_key, new_key) != 0:
                    raise context.error(
                        f"重新換線後不是同一精確事件：witness {witness} key {new_key}，"
                        f"site {other} key {other_key}",
                        new_sg, best, witness, notes,
                    )
            context.last_event = ((px, py), best, event_third, new_sg, new_key, witness)
            px, py = new_sg
            s_cur, cur_witness = new_key, witness

        # 4.6：未被 HP 交到的 edge 以代表點測試刪除（A-03 第 5 款；每次 merge O(n²)）。
        for eids, opposite in ((left_eids, right_ids), (right_eids, left_ids)):
            doomed = []
            for eid in eids:
                edge = self.edges[eid]
                if edge.touched:
                    continue
                if self._closer_opposite(context, edge, opposite):
                    doomed.append(eid)
            for eid in doomed:
                self._remove_edge(eid)
                eids.discard(eid)
        for edge in touched:
            edge.touched = False

        merged = left_eids | right_eids
        hp_eids = []
        for px, py, s0, s1, w0, w1 in segments:
            eid = self._add_edge(_PrivateEdge(px, py, s0, s1, w0, w1))
            hp_eids.append(eid)
            merged.add(eid)
        return hull, merged, hp_eids, context

    def _append_segment(self, context, segments, segment, notes=()) -> None:
        """S-01：HP 片段寫入前驗證兩端 witness 能精確重建端點 key。"""
        px, py, s0, s1, w0, w1 = segment
        problem = self._interval_problem(px, py, s0, s1, w0, w1)
        if problem is not None:
            raise context.error(f"HP 片段端點不合法：{problem}", (px, py), s1, w1, notes)
        segments.append(segment)

    def _next_event(self, context, px: int, py: int, s_cur: Key, cur_witness):
        """A-02：從 Px／Py 目前所有有效 incident edges 找 s>s_cur 的最小命中（含 touched）。

        回傳 (最小 key, [(edge id, 第三 site, 是否左 edge)], 候選說明)。
        """
        pts = self.pts
        a, b = pts[px], pts[py]
        best: Key | None = None
        hits: list[tuple[int, int, bool]] = []
        notes: list[tuple] = []
        for owner, is_left in ((px, True), (py, False)):
            for eid in self.incident[owner]:
                edge = self.edges[eid]
                # S-01：讀取候選區間前，先確認已存在的有限端點 witness 可精確重建。
                problem = self._edge_problem(edge)
                if problem is not None:
                    raise context.error(
                        f"已存在的有限端點不合法（{problem}）：{edge.describe(pts)}",
                        (px, py), s_cur, cur_witness, notes,
                    )
                z = edge.b if edge.a == owner else edge.a
                key = event_key(a, b, pts[z])
                if key is None:
                    notes.append((edge.a, edge.b, edge.lo, edge.hi, "平行（D=0）略過", None, None))
                    continue
                if compare(edge.lo, edge.hi) >= 0:
                    raise context.error(
                        f"已有狀態的上下界反向：{edge.describe(pts)}", (px, py), s_cur, cur_witness, notes
                    )
                if compare(key, s_cur) <= 0:
                    notes.append((edge.a, edge.b, edge.lo, edge.hi, "s 不大於 s_cur，排除", key, None))
                    continue
                third = py if is_left else px
                on_edge = event_key(pts[edge.a], pts[edge.b], pts[third])
                if on_edge is None:
                    raise context.error(
                        f"有限事件在 edge 上沒有合法 witness：{edge.describe(pts)}",
                        (px, py), key, third, notes,
                    )
                if compare(edge.lo, on_edge) > 0 or compare(on_edge, edge.hi) > 0:
                    notes.append((edge.a, edge.b, edge.lo, edge.hi, "交點不在 edge 閉區間內，排除", key, on_edge))
                    continue
                notes.append((edge.a, edge.b, edge.lo, edge.hi, "命中", key, on_edge))
                order = 1 if best is None else compare(best, key)
                if order > 0:
                    best, hits = key, [(eid, z, is_left)]
                elif order == 0:
                    hits.append((eid, z, is_left))
        return best, hits, notes

    def _event_sites(self, context, px, py, third, left_ids, right_ids, best, notes):
        """A-03 第 4 款：以非共線事件 triple 的 incircle=0 收齊本子問題的 A／B。"""
        pts = self.pts
        a, b, c = pts[px], pts[py], pts[third]
        a_side, b_side = [], []
        for ids, sink in ((left_ids, a_side), (right_ids, b_side)):
            for i in ids:
                if i in (px, py, third):
                    sink.append(i)
                    continue
                position = incircle(a, b, c, pts[i])
                if position > 0:
                    raise context.error(
                        f"事件圓內出現更近 site {i} {pts[i]}（候選／區間不一致）",
                        (px, py), best, third, notes,
                    )
                if position == 0:
                    sink.append(i)
        if px not in a_side or py not in b_side:
            raise context.error("事件 A／B 不含目前 SG", (px, py), best, third, notes)
        return a_side, b_side

    def _truncate(self, context, eid, edge, z, sg, best, notes) -> None:
        """A-02：Δ_z(s)=A_z−B_z·s ≥ 0 與既有閉區間取交集；空或單點區間刪除。"""
        pts = self.pts
        big_a, big_b = side_coefficients(pts[edge.a], pts[edge.b], pts[z])
        if big_b > 0:
            bound = normalize(big_a, big_b)
            if compare(bound, edge.hi) < 0:
                edge.hi, edge.hi_witness = bound, z
        elif big_b < 0:
            bound = normalize(big_a, big_b)
            if compare(bound, edge.lo) > 0:
                edge.lo, edge.lo_witness = bound, z
        elif big_a < 0:
            self._remove_edge(eid)
            return
        edge.public = None
        if compare(edge.lo, edge.hi) >= 0:
            self._remove_edge(eid)

    def _closer_opposite(self, context, edge: _PrivateEdge, opposite) -> bool:
        """代表點 Nr/Dr 上若有對側 site z 使 A_z·Dr − B_z·Nr < 0，則 z 更近。

        S-01：計算代表點前先驗證兩端 witness，避免損壞的 key 靜默造成錯刪或漏刪。
        """
        pts = self.pts
        problem = self._edge_problem(edge)
        if problem is not None:
            raise context.stage_error(DELETION_STAGE, f"已存在的有限端點不合法（{problem}）", edge)
        nr, dr = representative(edge.lo, edge.hi)
        (xa, ya), (xb, yb) = pts[edge.a], pts[edge.b]
        dx, dy = xb - xa, yb - ya
        for z in opposite:
            zx, zy = pts[z]
            big_a = (zx - xa) * (zx - xb) + (zy - ya) * (zy - yb)
            big_b = 2 * (dx * (zy - ya) - dy * (zx - xa))
            if big_a * dr - big_b * nr < 0:
                return True
        return False


class _Context:
    """A-03 第 8 款診斷訊息所需的 merge 狀態。"""

    def __init__(self, builder: _Builder, lo: int, mid: int, hi: int, upper, lower) -> None:
        self.builder, self.lo, self.mid, self.hi = builder, lo, mid, hi
        self.upper, self.lower = upper, lower
        # 最後一次完成換線的事件：(舊 SG, 事件 key, 事件 witness, 新 SG, 新線 key, 新線 witness)。
        self.last_event: tuple | None = None

    def _header(self, stage: str, reason: str) -> list[str]:
        pts = self.builder.pts
        return [
            f"拓撲診斷（階段：{stage}）：{reason}",
            f"子問題 [{self.lo}, {self.hi})，S_L=[{self.lo}, {self.mid})、S_R=[{self.mid}, {self.hi})",
            f"sites：{', '.join(f'{i}:{pts[i]}' for i in range(self.lo, self.hi))}",
            f"upper bridge {self.upper}，lower bridge {self.lower}",
        ]

    def error(self, reason: str, sg, key, witness, notes=()) -> TopologyDiagnosticError:
        """HP 迴圈中（有 active SG）的診斷。"""
        pts = self.builder.pts
        lines = self._header(HP_LOOP_STAGE, reason)
        lines.append(f"SG {sg}，事件／線 key {key!r}，witness {witness}")
        for a, b, lo, hi, reason, key_on_line, key_on_edge in notes:
            lines.append(
                f"候選 edge ({a},{b}) {pts[a]}–{pts[b]} s∈[{lo!r}, {hi!r}]：{reason}"
                f"（線上 key {key_on_line}，edge 上 key {key_on_edge}）"
            )
        return TopologyDiagnosticError("\n".join(lines))

    def stage_error(self, stage: str, reason: str, edge: _PrivateEdge) -> TopologyDiagnosticError:
        """HP 迴圈結束後（代表點刪除、公開轉接）的診斷；此時沒有 active SG（S-02）。"""
        lines = self._header(stage, reason)
        lines.append(f"相關 edge：{edge.describe(self.builder.pts)}")
        if self.last_event is None:
            lines.append("本次 merge 最後事件：無（HP 沒有有限事件）")
        else:
            old_sg, key, witness, new_sg, new_key, new_witness = self.last_event
            lines.append(
                f"本次 merge 最後事件：舊 SG {old_sg}，事件 key {key!r}，witness {witness}；"
                f"新 SG {new_sg}，新線 key {new_key!r}，witness {new_witness}"
            )
        lines.append(
            f"不適用：active SG、目前事件／線 key 與候選包含／排除原因"
            f"（{stage}在 HP 迴圈結束後執行，沒有 active SG）"
        )
        return TopologyDiagnosticError("\n".join(lines))


def iter_construct(points: Sequence[Point]) -> Construction:
    """驗證值域並去重排序一次後，回傳逐步產生事件的 generator（return VoronoiResult）。

    值域錯誤在呼叫時即拋出 InputDomainError，不產生任何事件。
    """
    # 先具體化：傳入 iterator 時驗證與 input_points 須讀到同一份資料。
    points = list(points)
    ints = _validate(points)
    original = tuple(tuple(p) for p in points)
    return _run(original, tuple(sorted(set(ints))))


def _run(original: tuple, unique: tuple[IntPoint, ...]) -> Construction:
    builder = _Builder(unique)
    n = len(unique)
    if n == 0:
        return VoronoiResult(original, VoronoiDiagram((), (), (), ()))
    diagram, _ = yield from builder.solve(0, n, 0)
    return VoronoiResult(original, diagram)


def construct(points: Sequence[Point]) -> VoronoiResult:
    """耗盡 iter_construct，取得 StopIteration.value。"""
    generator = iter_construct(points)
    while True:
        try:
            next(generator)
        except StopIteration as stop:
            return stop.value
