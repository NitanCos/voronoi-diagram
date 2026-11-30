# Copyright (c) 2026 NitanCos
# NSYSU Design and Analysis of Algorithms — Term Project: Voronoi Diagram (Divide-and-Conquer)

"""Phase 2 測資：data/phase2 的具名 fixture 與規格 §13.2 的對抗性輸入產生器（固定 seed，可重現）。

data/phase2/*.in 的格式與 data/custom 相同（`# case:` 標記、`# 用途：`／`# 來源：` 說明、檔尾 0），
以 voronoi.io_formats.parse_input 解析。tests/support 已凍結，本模組只匯入其公開函式，不修改。
"""

from io import BytesIO
from itertools import combinations
from math import gcd, isqrt
from pathlib import Path
from random import Random

from tests.support.fixtures import CASE_MARK, Fixture, general_points, render_case
from voronoi.io_formats import InputCase, InputStop, parse_input

ROOT = Path(__file__).resolve().parents[2]
PHASE2 = ROOT / "data" / "phase2"
NAMED_FILE = "named.in"


def load_cases(path: Path) -> list[Fixture]:
    """讀取一個 .in 檔；每個 `# case:` 區塊恰好一組測資。"""
    chunks: list[tuple[str, list[str]]] = []
    for line in path.read_text(encoding="utf-8").splitlines(keepends=True):
        if line.startswith(CASE_MARK):
            chunks.append((line[len(CASE_MARK):].strip(), []))
        elif chunks:
            chunks[-1][1].append(line)
    fixtures = []
    for case_id, body in chunks:
        items = list(parse_input(BytesIO("".join(body).encode("utf-8"))))
        if not items or not isinstance(items[0], InputCase):
            raise ValueError(f"{path.name}:{case_id} 沒有測資")
        if len(items) > 2 or (len(items) == 2 and not isinstance(items[1], InputStop)):
            raise ValueError(f"{path.name}:{case_id} 含多組測資；每個 case 只能一組")
        notes = tuple(l.strip()[1:].strip() for l in body if l.startswith("#"))
        fixtures.append(Fixture(path.name, case_id, items[0].points, notes))
    ids = [f.case_id for f in fixtures]
    if len(set(ids)) != len(ids):
        raise ValueError(f"{path.name} 有重複的 case id")
    return fixtures


def phase2_files() -> list[str]:
    return sorted(p.name for p in PHASE2.glob("*.in"))


def all_phase2() -> list[Fixture]:
    return [f for name in phase2_files() for f in load_cases(PHASE2 / name)]


def named() -> dict[str, Fixture]:
    return {f.case_id: f for f in load_cases(PHASE2 / NAMED_FILE)}


# ---- 高度數 cell（Astra Q8；規格 §13.1 high-degree-paused-owner） ----

HIGH_DEGREE_KS = (4, 8, 16, 32, 64, 100)
HIGH_DEGREE_STORED = (4, 16, 100)  # 這三組另存於 named.in，供人工檢視；其餘只由程式產生。


def high_degree_points(k: int) -> tuple[tuple[int, int], ...]:
    """k 個 (100, 250+⌊100i/(k−1)⌋)、中心 (200,300)、k+1 個 (400, ⌊600i/k⌋)；共 m=2k+2 點。

    左列 y 只有 101 個整數值，所以 k≤101、m≤204（規格 §13.2「m 最多約 2000」為已知勘誤）。
    """
    if not 2 <= k <= 101:
        raise ValueError("high-degree 構造只在 2≤k≤101 時各點相異")
    left = [(100, 250 + (100 * i) // (k - 1)) for i in range(k)]
    right = [(400, (600 * i) // k) for i in range(k + 1)]
    return tuple(left + [(200, 300)] + right)


# ---- 近共線條帶 ----

def near_collinear_strip(rng: Random, n: int, width: int, *, rise: int = 1, run: int = 3) -> list[tuple[int, int]]:
    """沿直線 y = 200 + ⌊x·rise/run⌋ 上方 [0, width] 的整數條帶取 n 個相異點，輸入順序隨機。

    去重規則：只取相異點；n 超過條帶內格點數時拋錯（不默默縮小 n）。width=0 即一條折線格點
    （⌊⌋ 造成階梯，不保證全共線；每一條真正的直線最多只有 601 個格點）。
    """
    cells = [(x, 200 + (x * rise) // run + d) for x in range(601) for d in range(width + 1)]
    cells = [p for p in cells if 0 <= p[1] <= 600]
    if n > len(cells):
        raise ValueError(f"條帶寬度 {width} 只有 {len(cells)} 個格點，不足 n={n}")
    points = rng.sample(cells, n)
    return points


# ---- 小格點子集 ----

GRID3 = tuple((x, y) for x in (200, 300, 400) for y in (200, 300, 400))


def grid3_subsets() -> list[tuple[tuple[int, int], ...]]:
    """3×3 格點的全部 4～9 點子集，依 itertools.combinations 的順序；共 382 組。"""
    return [subset for size in range(4, 10) for subset in combinations(GRID3, size)]


# ---- 兩直列、三直列 ----

def columns(rng: Random, xs: tuple[int, ...], per_column: int) -> list[tuple[int, int]]:
    """每個 x 取 per_column 個相異 y（≤601），輸入順序隨機。"""
    if per_column > 601:
        raise ValueError("每列最多 601 個整數點")
    points = [(x, y) for x in xs for y in rng.sample(range(601), per_column)]
    rng.shuffle(points)
    return points


# ---- 大型混合隨機（共線、共圓、格點、重複點） ----

def _lattice_circle(center: tuple[int, int], radius: int) -> list[tuple[int, int]]:
    cx, cy = center
    result = []
    for dx in range(-radius, radius + 1):
        dy2 = radius * radius - dx * dx
        dy = isqrt(dy2)
        if dy * dy == dy2:
            for sy in {dy, -dy}:
                p = (cx + dx, cy + sy)
                if 0 <= p[0] <= 600 and 0 <= p[1] <= 600:
                    result.append(p)
    return result


CIRCLE_RADII = (5, 25, 50, 65, 85, 125)


def mixed_large(rng: Random, n: int) -> list[tuple[int, int]]:
    """n 個原始點（含重複）：約 10% 重複、20% 共線、20% 整數共圓、15% 格點區塊，其餘均勻隨機。"""
    points: list[tuple[int, int]] = []
    while len(points) < n:
        roll = rng.random()
        if points and roll < 0.10:
            points.append(rng.choice(points))
        elif len(points) >= 2 and roll < 0.30:
            p, q = rng.sample(points, 2)
            dx, dy = q[0] - p[0], q[1] - p[1]
            if (dx, dy) == (0, 0):
                continue
            g = gcd(dx, dy)
            dx, dy = dx // g, dy // g
            for k in range(1, rng.randint(2, 6)):
                r = (p[0] + k * dx, p[1] + k * dy)
                if 0 <= r[0] <= 600 and 0 <= r[1] <= 600:
                    points.append(r)
        elif roll < 0.50:
            circle = _lattice_circle((rng.randint(0, 600), rng.randint(0, 600)), rng.choice(CIRCLE_RADII))
            points.extend(rng.sample(circle, min(len(circle), rng.randint(4, 12))))
        elif roll < 0.65:
            step = rng.choice((10, 20, 50))
            x0, y0 = rng.randrange(0, 601, step), rng.randrange(0, 601, step)
            for i in range(3):
                for j in range(3):
                    p = (x0 + i * step, y0 + j * step)
                    if p[0] <= 600 and p[1] <= 600:
                        points.append(p)
        else:
            points.append((rng.randint(0, 600), rng.randint(0, 600)))
    return points[:n]


SMALL_RANDOM_SPECS = tuple((n, 20261019 + 100 * n + i) for n in (10, 30, 100, 300) for i in range(3))
LARGE_RANDOM_SPECS = tuple(
    (kind, n, 20261019 + 7 * n + offset)
    for n in (500, 1000, 2000, 3000)
    for kind, offset in (("mixed", 0), ("general", 1))
)


def random_case(kind: str, n: int, seed: int) -> list[tuple[int, int]]:
    rng = Random(seed)
    if kind == "mixed":
        return mixed_large(rng, n)
    if kind == "general":
        return general_points(rng, n)
    raise ValueError(kind)


# ---- 對抗性輸入族（規格 §13.2） ----

STRIP_SPECS = ((1, 150), (2, 300), (5, 300))  # (寬度, 點數)；一般執行
STRIP_SPECS_SLOW = ((1, 1200), (5, 2000))
COLUMN_SPECS = (((100, 400), 40), ((100, 300, 500), 40))
COLUMN_SPECS_SLOW = (((100, 400), 601), ((100, 300, 500), 600))


def adversarial_cases(*, slow: bool) -> list[tuple[str, list[tuple[int, int]]]]:
    """(名稱, 點集)；slow=True 時只回傳大型輸入（m≈1200～2000）。"""
    cases: list[tuple[str, list[tuple[int, int]]]] = []
    if not slow:
        cases += [(f"high-degree-k{k}", list(high_degree_points(k))) for k in HIGH_DEGREE_KS]
    strips = STRIP_SPECS_SLOW if slow else STRIP_SPECS
    for width, n in strips:
        cases.append((f"strip-w{width}-n{n}", near_collinear_strip(Random(9000 + 31 * width + n), n, width)))
    for xs, per in COLUMN_SPECS_SLOW if slow else COLUMN_SPECS:
        cases.append((f"columns{len(xs)}-per{per}", columns(Random(9100 + 7 * len(xs) + per), xs, per)))
    return cases


# ---- public-float-order：seed 205 的非共線 triple ----

ASTRA_FLOAT_TRIPLE = ((185, 101), (230, 530), (201, 233))
FLOAT_SEED = 205
FLOAT_TRIPLES = 500
FLOAT_TRIPLES_SLOW = 10000


def float_triples(count: int, seed: int = FLOAT_SEED) -> list[tuple[tuple[int, int], ...]]:
    """count 組相異、非共線的整數 triple（自有產生器；Astra 的 seed 205 腳本不在 repo，無法逐組重現）。"""
    rng = Random(seed)
    triples = []
    while len(triples) < count:
        a, b, c = ((rng.randint(0, 600), rng.randint(0, 600)) for _ in range(3))
        if (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0]) != 0:
            triples.append((a, b, c))
    return triples


def render_named_high_degree(k: int) -> str:
    """named.in 中 high-degree-paused-owner-k{k} 區塊的標準文字（供重現性測試比對）。"""
    return render_case(
        f"high-degree-paused-owner-k{k}",
        [
            f"用途：計數門檻與反向測試的高度數構造，k={k}、m={2 * k + 2}；中心 (200,300) 的 cell 度數高、"
            "HP 長時間停在同一 owner。",
            "來源：Astra Q8（docs/reviews/PHASE2_SPEC_REVIEW_ASTRA.md）；由 tests/phase2/fixtures.py "
            "的 high_degree_points 產生。",
        ],
        high_degree_points(k),
    )
