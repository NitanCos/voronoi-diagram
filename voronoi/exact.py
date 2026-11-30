# Copyright (c) 2026 NitanCos
# NSYSU Design and Analysis of Algorithms — Term Project: Voronoi Diagram (Divide-and-Conquer)

"""A-03 的整數精確計算；只用 Python int，不用 EPS、float 或 Fraction。

座標皆為整數 site。平分線以 canonical owners a<b 表示為 m + s·w，
m=(a+b)/2、w=J(b-a)=(-(b_y-a_y), b_x-a_x)。有限參數 s 以整數 key (N, D)、D>0
表示 s=N/D；無界端使用獨立的 NEG_INF／POS_INF sentinel。比較一律交叉相乘。

設 z 為另一 site，Δ_z(s)=|p(s)-z|²−|p(s)-a|²=A_z−B_z·s，其中
A_z=(z-a)·(z-b)、B_z=2·cross(b-a, z-a)。Δ_z<0 表示 z 比 owners 更近；
第三 site c 與兩 owner 等距之點即 Δ_c=0 的 s=A_c/B_c（事件 key）。
"""

type IntPoint = tuple[int, int]


class _Infinity:
    """無界端 sentinel；與任何有限 key 比較時分別恆小／恆大。"""

    __slots__ = ("sign",)

    def __init__(self, sign: int) -> None:
        self.sign = sign

    def __repr__(self) -> str:
        return "-∞" if self.sign < 0 else "+∞"


NEG_INF = _Infinity(-1)
POS_INF = _Infinity(1)

type Key = tuple[int, int] | _Infinity


def cross(ox: int, oy: int, px: int, py: int) -> int:
    return ox * py - oy * px


def orient(a: IntPoint, b: IntPoint, c: IntPoint) -> int:
    """cross(b-a, c-a)；> 0、= 0、< 0 分別為正 cross 側、共線、負 cross 側。"""
    return (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0])


def incircle(a: IntPoint, b: IntPoint, c: IntPoint, d: IntPoint) -> int:
    """d 相對非共線 a、b、c 外接圓：1 在圓內、0 在圓上、-1 在圓外。

    行列式符號隨 orient(a,b,c) 翻轉，因此同時乘上 orient 的符號（A-03 第 2 款）。
    """
    o = orient(a, b, c)
    if o == 0:
        raise ValueError(f"incircle 只對非共線 triple 定義：{a} {b} {c}")
    rows = []
    for p in (a, b, c):
        x, y = p[0] - d[0], p[1] - d[1]
        rows.append((x, y, x * x + y * y))
    (x0, y0, w0), (x1, y1, w1), (x2, y2, w2) = rows
    det = x0 * (y1 * w2 - w1 * y2) - y0 * (x1 * w2 - w1 * x2) + w0 * (x1 * y2 - y1 * x2)
    value = det if o > 0 else -det
    return (value > 0) - (value < 0)


def side_coefficients(a: IntPoint, b: IntPoint, z: IntPoint) -> tuple[int, int]:
    """(A_z, B_z)，保留原符號（A-03 第 5 款）；不可當成 key 正規化。"""
    big_a = (z[0] - a[0]) * (z[0] - b[0]) + (z[1] - a[1]) * (z[1] - b[1])
    big_b = 2 * ((b[0] - a[0]) * (z[1] - a[1]) - (b[1] - a[1]) * (z[0] - a[0]))
    return big_a, big_b


def normalize(numerator: int, denominator: int) -> tuple[int, int]:
    """D<0 時同時翻 N、D（A-03 第 3 款）；D 不可為 0。"""
    if denominator == 0:
        raise ValueError("key 的分母不可為 0")
    if denominator < 0:
        return -numerator, -denominator
    return numerator, denominator


def event_key(a: IntPoint, b: IntPoint, c: IntPoint) -> tuple[int, int] | None:
    """owners a<b 的平分線上與 c 等距之點的 key；a、b、c 共線（D=0，平行）回傳 None。"""
    big_a, big_b = side_coefficients(a, b, c)
    if big_b == 0:
        return None
    return normalize(big_a, big_b)


def compare(p: Key, q: Key) -> int:
    """回傳 -1、0、1；sentinel 與有限 key 皆可比較。"""
    if isinstance(p, _Infinity) or isinstance(q, _Infinity):
        sp = p.sign if isinstance(p, _Infinity) else 0
        sq = q.sign if isinstance(q, _Infinity) else 0
        return (sp > sq) - (sp < sq)
    left = p[0] * q[1]
    right = q[0] * p[1]
    return (left > right) - (left < right)


def less(p: Key, q: Key) -> bool:
    return compare(p, q) < 0


def side_sign(big_a: int, big_b: int, key: tuple[int, int]) -> int:
    """sign(Δ_z(s)) 於 s=N/D（D>0）：sign(A_z·D − B_z·N)。負值表示 z 更近。"""
    value = big_a * key[1] - big_b * key[0]
    return (value > 0) - (value < 0)


def representative(lo: Key, hi: Key) -> tuple[int, int]:
    """4.6 代表點參數（A-03 第 5 款）：有限段取真正中點、ray 取端點 ±1、完整直線取 0。"""
    if isinstance(lo, _Infinity) and isinstance(hi, _Infinity):
        return 0, 1
    if isinstance(hi, _Infinity):
        return lo[0] + lo[1], lo[1]
    if isinstance(lo, _Infinity):
        return hi[0] - hi[1], hi[1]
    n0, d0 = lo
    n1, d1 = hi
    return n0 * d1 + n1 * d0, 2 * d0 * d1


def circumcenter(a: IntPoint, b: IntPoint, c: IntPoint) -> tuple[int, int, int]:
    """非共線 triple 外心的整數 (X, Y, W)，外心 = (X/W, Y/W)，W ≠ 0。"""
    w = 2 * orient(a, b, c)
    if w == 0:
        raise ValueError(f"共線 triple 沒有有限外心：{a} {b} {c}")
    sa = a[0] * a[0] + a[1] * a[1]
    sb = b[0] * b[0] + b[1] * b[1]
    sc = c[0] * c[0] + c[1] * c[1]
    x = sa * (b[1] - c[1]) + sb * (c[1] - a[1]) + sc * (a[1] - b[1])
    y = sa * (c[0] - b[0]) + sb * (a[0] - c[0]) + sc * (b[0] - a[0])
    return x, y, w
