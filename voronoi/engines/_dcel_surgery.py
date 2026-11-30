# Copyright (c) 2026 NitanCos
# NSYSU Design and Analysis of Algorithms — Term Project: Voronoi Diagram (Divide-and-Conquer)

"""dcel engine 的拓撲手術（規格 v1.2 §9.4）。

HP 迴圈期間只讀拓撲鏈接；手術在 HP 完成、dead 集合確定之後一次進行（讀寫分離）。
- 事件 ports（§9.4.1）：候選以 half-edge 上的事件身份標記去重（命中 edge 的兩條 half-edge、頂點旋轉的 outgoing
  與其 twin、在 q_i 相接的兩段 HP 的 half-edge）；去掉 dead 的，以**目前**端點的精確外心判斷 origin／dest 是否等於 q_i，
  依 owner 排序（O(k log k)）後配對：恰好一條 incoming 與一條 outgoing 才連接，其他情況拋出診斷。
- 缺口（§9.4.2）：受影響的 cell（HP owner 與本次有 edge 被截斷或刪除的 owner）以 [lo, hi) 的布林標記陣列記錄、
  依 index 線性走訪；以原缺口記錄中仍活著且端點仍在無限遠的 half-edge，加上 HP 首末段的 half-edge（兩個方向都收）
  為候選，恰好一進一出時連接。
- port_links 計成功建立的 incoming→outgoing next 轉移數（ports 與缺口各 1；全共線：單一 site→半平面 1、半平面→帶狀 2）。
- fast path 不使用 dict／set（HP 迴圈的重複 SG 診斷除外，見 _dcel_merge）。
- 全共線合併（§9.4.4）與 HP edge 建立（§9.4.3）。
"""

from voronoi.exact import NEG_INF, POS_INF

SURGERY_STAGE = "DCEL 手術"

COLLINEAR_STAGE = "全共線合併"


def _attach_full_line(half, context, edge, counter) -> None:
    """把 HP 完整直線的 half-edge 接到它的 cell：單一 site → 半平面；半平面 → 帶狀（§9.4.4）。

    port_links 計成功建立的 incoming→outgoing next 轉移：單一 site→半平面為 1（自環），半平面→帶狀為 2。
    """
    cell = half.cell
    if not cell.gap_out and not cell.gap_in:
        half.next = half.prev = half
        cell.gap_out, cell.gap_in = [half], [half]
        counter.port_links += 1
        return
    if len(cell.gap_out) == 1 and cell.gap_out == cell.gap_in and cell.gap_out[0].next is cell.gap_out[0]:
        g = cell.gap_out[0]
        g.next = g.prev = half
        half.next = half.prev = g
        cell.gap_out, cell.gap_in = [g, half], [g, half]
        counter.port_links += 2
        return
    raise context.stage_error(
        COLLINEAR_STAGE,
        f"bridge site {half.owner} 的 cell 不是單一 site 或半平面（gap_out {len(cell.gap_out)}、gap_in {len(cell.gap_in)}）",
        edge,
    )


def collinear_merge(builder, context, pair, counter):
    """upper=lower：HP 為 bridge pair 的一條完整直線，不刪除任何 edge；只更新兩個 bridge site 的 cell。"""
    x, y = pair
    edge = builder.new_edge(x, y, NEG_INF, POS_INF)
    for half in (edge.h_a, edge.h_b):
        _attach_full_line(half, context, edge, counter)
    return edge


def build_hp_edges(merge, segments, events):
    """§9.4.3 建立 HP edge（owners Px<Py，F2 方向），再以 ports 與缺口規則重建拓撲鏈接。"""
    builder = merge.builder
    hp_edges = [builder.new_edge(px, py, s0, s1, w0, w1) for px, py, s0, s1, w0, w1 in segments]
    _link_ports(merge, hp_edges, events)
    _link_gaps(merge, hp_edges)
    return hp_edges


def _endpoint_point(merge, edge, key, witness):
    from voronoi.engines._dcel_merge import exact_point

    if key is NEG_INF or key is POS_INF:
        return None
    return exact_point(merge.pts, edge.a, edge.b, witness)


def _link_ports(merge, hp_edges, events) -> None:
    """每個事件：以事件身份標記去重候選，依 owner 排序後配對（O(k log k)，不用 dict／set）。"""
    counter = merge.counter
    builder = merge.builder
    for index, event in enumerate(events):
        builder.port_serial += 1
        tag = builder.port_serial
        candidates = []

        def add(h):
            if h.port_tag != tag:
                h.port_tag = tag
                candidates.append(h)

        for g in event.hits:
            add(g)
            add(g.twin)
        for h in merge.vertex_port_candidates(event.rotations):
            add(h)
        for edge in (hp_edges[index], hp_edges[index + 1]):
            add(edge.h_a)
            add(edge.h_b)
        counter.port_checks += len(candidates)
        ends = []  # (owner, 0=incoming／1=outgoing, half-edge)
        for h in candidates:
            if h.edge.dead:
                continue
            if _endpoint_point(merge, h.edge, h.origin, h.origin_witness) == event.q:
                ends.append((h.owner, 1, h))
            if _endpoint_point(merge, h.edge, h.dest, h.dest_witness) == event.q:
                ends.append((h.owner, 0, h))
        ends.sort(key=lambda item: item[0])
        i = 0
        while i < len(ends):
            owner = ends[i][0]
            j = i
            while j < len(ends) and ends[j][0] == owner:
                j += 1
            ins = [h for _, kind, h in ends[i:j] if kind == 0]
            outs = [h for _, kind, h in ends[i:j] if kind == 1]
            if len(ins) != 1 or len(outs) != 1:
                raise merge.context.stage_error(
                    SURGERY_STAGE,
                    f"ports 配對失敗：事件 {index} 的點 {event.q}，owner {owner} 有 {len(ins)} 條 incoming、"
                    f"{len(outs)} 條 outgoing（應恰好各 1 條或都沒有）",
                    (ins or outs)[0].edge,
                )
            ins[0].next, outs[0].prev = outs[0], ins[0]
            counter.port_links += 1
            i = j


def _link_gaps(merge, hp_edges) -> None:
    """受影響 cell 以 [lo, hi) 的布林標記陣列記錄，依 index 線性走訪；各 cell 的重連互相獨立。"""
    lo = merge.lo
    affected = [False] * (merge.hi - lo)
    for edge in hp_edges:
        affected[edge.a - lo] = affected[edge.b - lo] = True
    for edge in merge.child_edges:
        if edge.hit or edge.dead:
            affected[edge.a - lo] = affected[edge.b - lo] = True
    ends = (hp_edges[0], hp_edges[-1])
    for offset, flagged in enumerate(affected):
        if not flagged:
            continue
        site = lo + offset
        cell = merge.cells[site]
        candidates = []  # 至多 2+2+4 條，以身份去重
        for h in cell.gap_out + cell.gap_in:
            if not h.edge.dead and not any(h is c for c in candidates):
                candidates.append(h)
        for edge in ends:
            for h in (edge.h_a, edge.h_b):
                if h.owner == site and not any(h is c for c in candidates):
                    candidates.append(h)
        outs = [h for h in candidates if h.dest_at_infinity()]
        ins = [h for h in candidates if h.origin_at_infinity()]
        if len(outs) == 1 and len(ins) == 1:
            outs[0].next, ins[0].prev = ins[0], outs[0]
            cell.gap_out, cell.gap_in = [outs[0]], [ins[0]]
            merge.counter.port_links += 1
        elif not outs and not ins:
            cell.gap_out, cell.gap_in = [], []
        else:
            raise merge.context.stage_error(
                SURGERY_STAGE,
                f"缺口連接失敗：site {site} 的 cell 有 {len(outs)} 條 dest=∞、{len(ins)} 條 origin=∞ 的候選",
                (outs or ins)[0].edge,
            )
