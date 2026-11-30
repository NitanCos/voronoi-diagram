# Copyright (c) 2026 NitanCos
# NSYSU Design and Analysis of Algorithms — Term Project: Voronoi Diagram (Divide-and-Conquer)

"""dcel engine 的記錄與 live ring（規格 v1.2 §2.1、§2.2、§2.4、§8.4、§8.6）。

- `_DEdge`：canonical owners a<b、精確閉區間 lo／hi（key (N,D)，D>0，或 ±∞ sentinel）與 witness，
  兩條 half-edge `h_a`（owner a，沿 +w）、`h_b`（owner b，沿 −w），以及本次 merge 的狀態
  dead／hit／a02／certified／orig。`orig` 在第一次截斷時原子地整組保存。
- `_Half`：owner、edge、forward、twin、拓撲鏈接 next／prev（HP 迴圈期間不修改），
  live ring 鏈接 scan_next／scan_prev，以及所屬 `_Cell`。
- `_Cell`：每個 site 一個；gap_out／gap_in（dest／origin 在無限遠的 half-edge，各最多 2 條）、live_count。

live ring：`kill` 把 edge 的兩條 half-edge 從各自 cell 的 ring unlink，**被刪節點保留自己被刪時的
scan_next／scan_prev**；`live_next` 從 scan_next 起沿指標跳過 dead 節點。dead 是永久的，所以這條鏈
在原循環順序上單調前進，停在「往後第一條活 half-edge」；只剩一條時它的 scan_next 指向自己（非空自環），
live_count 為 0 時才為空。
"""

from collections.abc import Sequence

from voronoi.exact import NEG_INF, POS_INF, IntPoint, Key
from voronoi.model import TopologyDiagnosticError


class _Cell:
    __slots__ = ("site", "gap_out", "gap_in", "live_count")

    def __init__(self, site: int) -> None:
        self.site = site
        self.gap_out: list["_Half"] = []
        self.gap_in: list["_Half"] = []
        self.live_count = 0


class _Half:
    __slots__ = ("owner", "edge", "forward", "twin", "next", "prev", "scan_next", "scan_prev", "cell", "port_tag")

    def __init__(self, owner: int, edge: "_DEdge", forward: bool, cell: _Cell) -> None:
        self.owner = owner
        self.edge = edge
        self.forward = forward
        self.cell = cell
        self.twin: _Half = self
        self.next: _Half = self
        self.prev: _Half = self
        self.scan_next: _Half = self
        self.scan_prev: _Half = self
        self.port_tag = -1  # 手術時 ports 候選去重用的事件身份標記（§9.4.1）

    # 目前端點（ports 與缺口使用）
    @property
    def origin(self) -> Key:
        return self.edge.lo if self.forward else self.edge.hi

    @property
    def dest(self) -> Key:
        return self.edge.hi if self.forward else self.edge.lo

    @property
    def origin_witness(self):
        return self.edge.lo_witness if self.forward else self.edge.hi_witness

    @property
    def dest_witness(self):
        return self.edge.hi_witness if self.forward else self.edge.lo_witness

    # 原 child 端點（本次 merge 第一次截斷前；判斷原頂點與旋轉使用，§2.1）
    @property
    def orig_origin(self) -> Key:
        lo, hi, _, _ = self.edge.original()
        return lo if self.forward else hi

    @property
    def orig_dest(self) -> Key:
        lo, hi, _, _ = self.edge.original()
        return hi if self.forward else lo

    def origin_at_infinity(self) -> bool:
        return self.origin is (NEG_INF if self.forward else POS_INF)

    def dest_at_infinity(self) -> bool:
        return self.dest is (POS_INF if self.forward else NEG_INF)


class _DEdge:
    __slots__ = (
        "a", "b", "lo", "hi", "lo_witness", "hi_witness", "public", "h_a", "h_b",
        "dead", "hit", "a02", "certified", "orig",
    )

    def __init__(self, a: int, b: int, lo: Key, hi: Key, lo_witness, hi_witness, cell_a: _Cell, cell_b: _Cell) -> None:
        self.a, self.b = a, b
        self.lo, self.hi = lo, hi
        self.lo_witness, self.hi_witness = lo_witness, hi_witness
        self.public = None
        self.dead = self.hit = self.a02 = self.certified = False
        self.orig: tuple | None = None
        self.h_a = _Half(a, self, True, cell_a)
        self.h_b = _Half(b, self, False, cell_b)
        self.h_a.twin, self.h_b.twin = self.h_b, self.h_a

    def save_orig(self) -> None:
        """第一次截斷前原子地保存 (lo, hi, lo_witness, hi_witness)。"""
        if self.orig is None:
            self.orig = (self.lo, self.hi, self.lo_witness, self.hi_witness)

    def original(self) -> tuple:
        return self.orig if self.orig is not None else (self.lo, self.hi, self.lo_witness, self.hi_witness)

    def reset_merge_state(self) -> None:
        self.dead = self.hit = self.a02 = self.certified = False
        self.orig = None

    def describe(self, points: Sequence[IntPoint]) -> str:
        """與 baseline `_PrivateEdge.describe` 相同的格式（供 `baseline._Context` 的診斷訊息使用）。"""
        return (
            f"edge ({self.a},{self.b}) {points[self.a]}–{points[self.b]} "
            f"s∈[{self.lo!r}, {self.hi!r}] witness ({self.lo_witness}, {self.hi_witness})"
        )


# ---------------------------------------------------------------- live ring（§8.6）

def begin_ring(halves) -> None:
    """本次 merge 開始：scan 鏈接複製自拓撲鏈接，live_count 設為 cell 的 half-edge 數。"""
    for h in halves:
        h.scan_next, h.scan_prev = h.next, h.prev
        h.cell.live_count = 0
    for h in halves:
        h.cell.live_count += 1


def _unlink(h: _Half) -> None:
    p, n = h.scan_prev, h.scan_next
    if p is not h:
        p.scan_next = n
        n.scan_prev = p
    h.cell.live_count -= 1


def kill(edge: _DEdge) -> None:
    """設 dead 並把兩條 half-edge 從各自的 live ring unlink；被刪節點保留自己的 scan 鏈接。"""
    edge.dead = True
    _unlink(edge.h_a)
    _unlink(edge.h_b)


def ring_is_empty(cell: _Cell) -> bool:
    return cell.live_count == 0


def live_next(h: _Half, counter=None) -> _Half | None:
    """沿 scan_next 往後第一條活 half-edge；h 活著且唯一時回傳 h；cell 為空時回傳 None。"""
    if ring_is_empty(h.cell):
        return None
    x = h.scan_next
    while x.edge.dead:
        if counter is not None:
            counter.dead_link_steps += 1
        x = x.scan_next
    return x


def live_prev(h: _Half, counter=None) -> _Half | None:
    """live_next 的對稱版（右側沿 scan_prev）。"""
    if ring_is_empty(h.cell):
        return None
    x = h.scan_prev
    while x.edge.dead:
        if counter is not None:
            counter.dead_link_steps += 1
        x = x.scan_prev
    return x


# ---------------------------------------------------------------- 帶狀 cell 的缺口選擇（§8.4）

def _fail(reason: str) -> TopologyDiagnosticError:
    return TopologyDiagnosticError(f"拓撲診斷（階段：HP 建構）：帶狀 cell 的缺口選擇不一致：{reason}")


def strip_entry_direction(points: Sequence[IntPoint], px: int, py: int, owner: int, neighbors: Sequence[int]):
    """回傳帶狀 cell 中 HP 入口所在缺口的整數方向 d（d ∥ 帶狀方向，且 r·d>0，r=−w）。

    w=J(y−x)；帶狀方向 v=J(z−o)。r 與 v 不平行，或任一相鄰 z 不滿足 B>0 或 (B=0 且 C≥0) 時拋出診斷；
    B=2w·(z−o)、C=|z|²−|o|²−(x+y)·(z−o)。全部 int 運算。
    """
    (x0, y0), (x1, y1) = points[px], points[py]
    ox, oy = points[owner]
    w = (-(y1 - y0), x1 - x0)
    r = (-w[0], -w[1])
    if not neighbors:
        raise _fail(f"owner {owner} 沒有相鄰的共線 site")
    zx, zy = points[neighbors[0]]
    v = (-(zy - oy), zx - ox)
    for z in neighbors[1:]:
        qx, qy = points[z]
        if v[0] * (qx - ox) + v[1] * (qy - oy) != 0:
            raise _fail(f"相鄰 site {z} 與 owner {owner} 不共線")
    if r[0] * v[1] - r[1] * v[0] != 0:
        raise _fail(f"入口方向 r={r} 與帶狀方向 {v} 不平行")
    d = v if r[0] * v[0] + r[1] * v[1] > 0 else (-v[0], -v[1])
    sx, sy = x0 + x1, y0 + y1
    for z in neighbors:
        qx, qy = points[z]
        dzx, dzy = qx - ox, qy - oy
        big_b = 2 * (w[0] * dzx + w[1] * dzy)
        big_c = qx * qx + qy * qy - ox * ox - oy * oy - (sx * dzx + sy * dzy)
        if not (big_b > 0 or (big_b == 0 and big_c >= 0)):
            raise _fail(f"相鄰 site {z} 的 offset 檢查失敗：B={big_b}、C={big_c}")
    return d
