# Copyright (c) 2026 NitanCos
# NSYSU Design and Analysis of Algorithms — Term Project: Voronoi Diagram (Divide-and-Conquer)

"""載入 data/custom 與 data/official 的點集。

data/custom/*.in 使用與官方相同的輸入格式（n 後接 n 行 x y，# 為註解，檔尾 0）。
每組測資前以 `# case: <id>` 標記名稱，其後的註解說明用途與來源；
座標由 voronoi.io_formats.parse_input 解析，與 GUI／官方檔讀取路徑一致。
"""

from dataclasses import dataclass
from io import BytesIO
from math import gcd
from pathlib import Path
from random import Random

from voronoi.io_formats import InputCase, InputStop, parse_input, read_input

ROOT = Path(__file__).resolve().parents[2]
CUSTOM = ROOT / "data" / "custom"
OFFICIAL = ROOT / "data" / "official"
CASE_MARK = "# case:"


@dataclass(frozen=True)
class Fixture:
    file: str
    case_id: str
    points: tuple[tuple[int, int], ...]
    notes: tuple[str, ...]

    @property
    def id(self) -> str:
        return f"{self.file}:{self.case_id}"


def load_custom(name: str) -> list[Fixture]:
    path = CUSTOM / name
    lines = path.read_text(encoding="utf-8").splitlines(keepends=True)
    chunks: list[tuple[str, list[str]]] = []
    for line in lines:
        if line.startswith(CASE_MARK):
            chunks.append((line[len(CASE_MARK):].strip(), []))
        elif chunks:
            chunks[-1][1].append(line)
    fixtures = []
    for case_id, body in chunks:
        items = list(parse_input(BytesIO("".join(body).encode("utf-8"))))
        if not items or not isinstance(items[0], InputCase):
            raise ValueError(f"{name}:{case_id} 沒有測資")
        if len(items) > 2 or (len(items) == 2 and not isinstance(items[1], InputStop)):
            raise ValueError(f"{name}:{case_id} 含多組測資；每個 case 只能一組")
        notes = tuple(l.strip()[1:].strip() for l in body if l.startswith("#"))
        fixtures.append(Fixture(name, case_id, items[0].points, notes))
    ids = [f.case_id for f in fixtures]
    if len(set(ids)) != len(ids):
        raise ValueError(f"{name} 有重複的 case id")
    return fixtures


def custom_files() -> list[str]:
    return sorted(p.name for p in CUSTOM.glob("*.in"))


def all_custom() -> list[Fixture]:
    return [fixture for name in custom_files() for fixture in load_custom(name)]


def custom_by_id() -> dict[str, Fixture]:
    return {f.case_id: f for f in all_custom()}


def official_groups(name: str = "vd_testdata.in") -> list[Fixture]:
    fixtures = []
    for index, item in enumerate(read_input(OFFICIAL / name)):
        if isinstance(item, InputStop):
            break
        fixtures.append(Fixture(name, f"group{index + 1:02d}", item.points, ()))
    return fixtures


def sample_b_points() -> tuple[tuple[int, int], ...]:
    points = []
    for line in (OFFICIAL / "sample_b.txt").read_text(encoding="utf-8").splitlines():
        tokens = line.split()
        if tokens and tokens[0] == "P":
            points.append((int(tokens[1]), int(tokens[2])))
    return tuple(points)


# ---- 固定 seed 的隨機點集（產生結果另存於 data/custom/random_*.in 並凍結） ----

def mixed_points(rng: Random, n: int) -> list[tuple[int, int]]:
    """n 個原始點（含重複）：約 15% 重複既有點、20% 落在兩既有點連線的格點上，其餘隨機。"""
    points: list[tuple[int, int]] = []
    while len(points) < n:
        roll = rng.random()
        if points and roll < 0.15:
            points.append(rng.choice(points))
            continue
        if len(points) >= 2 and roll < 0.35:
            p, q = rng.sample(points, 2)
            dx, dy = q[0] - p[0], q[1] - p[1]
            if (dx, dy) != (0, 0):
                g = gcd(dx, dy)
                dx, dy = dx // g, dy // g
                ks = [k for k in range(-600, 601) if k not in (0, g)
                      and 0 <= p[0] + k * dx <= 600 and 0 <= p[1] + k * dy <= 600]
                if ks:
                    k = rng.choice(ks)
                    points.append((p[0] + k * dx, p[1] + k * dy))
                    continue
        points.append((rng.randint(0, 600), rng.randint(0, 600)))
    return points


def general_points(rng: Random, n: int) -> list[tuple[int, int]]:
    """n 個相異隨機點（是否為一般位置由 scipy_oracle.general_position_problem 另行檢查）。"""
    points: set[tuple[int, int]] = set()
    while len(points) < n:
        points.add((rng.randint(0, 600), rng.randint(0, 600)))
    return sorted(points)


# ---- 二面體對稱變換：同一幾何換方向／左右歸屬，用來暴露只在單一方向成立的符號錯誤 ----

DIHEDRAL = {
    "mirror-x": lambda x, y: (600 - x, y),
    "mirror-y": lambda x, y: (x, 600 - y),
    "rot180": lambda x, y: (600 - x, 600 - y),
    "transpose": lambda x, y: (y, x),
    "transpose-mirror-x": lambda x, y: (600 - y, x),
    "transpose-mirror-y": lambda x, y: (y, 600 - x),
    "anti-transpose": lambda x, y: (600 - y, 600 - x),
}

DIHEDRAL_BASES = (
    "r01",
    "r02-a-six",
    "r02-b",
    "collinear-bridge",
    "same-x-group",
    "far-circumcenter",
    "t1-projection",
    "a02-same-edge-twice-wide",
    "a03-representative-deletion",
)

RANDOM_EXACT_SPECS = tuple(
    (n, 153040064 + 100 * n + i) for n, count in ((4, 6), (5, 6), (8, 6), (16, 6), (30, 6), (50, 3))
    for i in range(count)
)


def transform(name: str, points):
    f = DIHEDRAL[name]
    return tuple(f(x, y) for x, y in points)


def render_case(case_id: str, notes, points) -> str:
    lines = [f"{CASE_MARK} {case_id}", *(f"# {note}" for note in notes), str(len(points))]
    lines.extend(f"{x} {y}" for x, y in points)
    return "\n".join(lines) + "\n"
