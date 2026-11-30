# Copyright (c) 2026 NitanCos
# NSYSU Design and Analysis of Algorithms — Term Project: Voronoi Diagram (Divide-and-Conquer)

"""手算的小型 VD，用於裁判自我測試（不經精確參考解或任何建構程式）。

每條 edge 以 F2 參數 p(s) = m + s·w 記錄，w = J(b−a) = (−(b_y−a_y), b_x−a_x)；
lo／hi 為 None 表示無界。s 值由人工代入 vertex 座標解出，推導寫在各項註解。
points 已依 lexical 排序且去重，index 即全域 site index。
"""

from dataclasses import dataclass
from fractions import Fraction as F

from tests.support.exact_vd import ExactEdge, IntPoint, float_parameters
from voronoi.model import Edge, VoronoiDiagram


@dataclass(frozen=True)
class HandVD:
    name: str
    points: tuple[IntPoint, ...]
    edges: dict[tuple[int, int], tuple[F | None, F | None]]
    vertices: frozenset[tuple[F, F]]
    hull: tuple[int, ...]

    def exact_edges(self) -> dict[tuple[int, int], ExactEdge]:
        return {pair: ExactEdge(*pair, lo, hi) for pair, (lo, hi) in self.edges.items()}

    def diagram(self) -> VoronoiDiagram:
        """以手算 s 區間建立公開 Edge（t = s·|w|）。"""
        points = tuple((float(x), float(y)) for x, y in self.points)
        edges = []
        for pair, exact in sorted(self.exact_edges().items()):
            m, u, t0, t1 = float_parameters(self.points, exact)
            edges.append(Edge(pair[0], pair[1], m, u, t0, t1))
        return VoronoiDiagram(points, tuple(range(len(points))), tuple(edges), self.hull)


HAND_VDS = (
    # 官方 sample_a 菱形：上 vertex (193, 11001/68)，下 vertex (193, 4440/17)。
    # (0,1)：w=(136,90)，m=(148,132)，x=148+136s=193 ⇒ s=45/136，ray 往 −w。
    # (0,2)：w=(−170,90)，m=(148,285)，148−170s=193 ⇒ s=−9/34，ray 往 +w。
    # (0,3)：w=(0,180)，m=(193,200)，s=(y−200)/180：上 −2599/12240，下 52/153。
    # (1,3)：w=(−136,90)，m=(238,132)，238−136s=193 ⇒ s=45/136。
    # (2,3)：w=(170,90)，m=(238,285)，238+170s=193 ⇒ s=−9/34。
    HandVD(
        "diamond",
        ((103, 200), (193, 64), (193, 370), (283, 200)),
        {
            (0, 1): (None, F(45, 136)),
            (0, 2): (F(-9, 34), None),
            (0, 3): (F(-2599, 12240), F(52, 153)),
            (1, 3): (None, F(45, 136)),
            (2, 3): (F(-9, 34), None),
        },
        frozenset({(F(193), F(11001, 68)), (F(193), F(4440, 17))}),
        (0, 1, 3, 2),
    ),
    # 直角等腰三角形，外心 (300,300)、半徑 200。
    # (0,1)：a=(100,300) b=(300,100)，w=(200,200)，m=(200,200)，外心 s=1/2，ray 遠離 (500,300) ⇒ s≤1/2。
    # (0,2)：w=(0,400)，m=(300,300)，外心 s=0，ray 遠離 (300,100) 即 +y ⇒ s≥0。
    # (1,2)：a=(300,100) b=(500,300)，w=(−200,200)，m=(400,200)，外心 s=1/2，ray 遠離 (100,300) ⇒ s≤1/2。
    HandVD(
        "right_isosceles",
        ((100, 300), (300, 100), (500, 300)),
        {(0, 1): (None, F(1, 2)), (0, 2): (F(0), None), (1, 2): (None, F(1, 2))},
        frozenset({(F(300), F(300))}),
        (0, 1, 2),
    ),
    # 不等邊三角形，三點都在以 (300,300) 為圓心、半徑 100 的圓上。
    # (0,1)：a=(240,380) b=(300,200)，w=(180,60)，m=(270,290)，外心 s=1/6；
    #        對 z=(400,300)：A=8000，B=48000，Δ=8000−48000s≥0 ⇒ s≤1/6。
    # (0,2)：a=(240,380) b=(400,300)，w=(80,160)，m=(320,340)，外心 s=−1/4；
    #        對 z=(300,200)：A=12000，B=−48000 ⇒ s≥−1/4。
    # (1,2)：a=(300,200) b=(400,300)，w=(−100,100)，m=(350,250)，外心 s=1/2；
    #        對 z=(240,380)：A=24000，B=48000 ⇒ s≤1/2。
    HandVD(
        "cocircle_scalene",
        ((240, 380), (300, 200), (400, 300)),
        {(0, 1): (None, F(1, 6)), (0, 2): (F(-1, 4), None), (1, 2): (None, F(1, 2))},
        frozenset({(F(300), F(300))}),
        (0, 1, 2),
    ),
    # 正方形，四點共圓於 (150,150)；兩條對角 pair 只在中心相接，不是 edge。
    # (0,1)：w=(−100,0)，m=(100,150)，中心 s=−1/2，ray 往 −x（+w）⇒ s≥−1/2。
    # (0,2)：w=(0,100)，m=(150,100)，中心 s=1/2，ray 往 −y ⇒ s≤1/2。
    # (1,3)：w=(0,100)，m=(150,200)，中心 s=−1/2，ray 往 +y ⇒ s≥−1/2。
    # (2,3)：w=(−100,0)，m=(200,150)，中心 s=1/2，ray 往 +x（−w）⇒ s≤1/2。
    HandVD(
        "square",
        ((100, 100), (100, 200), (200, 100), (200, 200)),
        {
            (0, 1): (F(-1, 2), None),
            (0, 2): (None, F(1, 2)),
            (1, 3): (F(-1, 2), None),
            (2, 3): (None, F(1, 2)),
        },
        frozenset({(F(150), F(150))}),
        (0, 2, 3, 1),
    ),
    # Astra R-01：外心 (200,200)。
    # (0,1)：w=(0,200)，m=(200,100)，s=1/2（t=100），ray 往 −y ⇒ s≤1/2。
    # (0,2)：w=(−200,200)，m=(200,200)，s=0，ray 往 (−1,1)=+w ⇒ s≥0。
    # (1,2)：w=(−200,0)，m=(300,200)，300−200s=200 ⇒ s=1/2，ray 往 +x ⇒ s≤1/2。
    HandVD(
        "r01_triangle",
        ((100, 100), (300, 100), (300, 300)),
        {(0, 1): (None, F(1, 2)), (0, 2): (F(0), None), (1, 2): (None, F(1, 2))},
        frozenset({(F(200), F(200))}),
        (0, 1, 2),
    ),
    # Astra R-02 反例 B：vertices (150,50)、(150,350)、(450,200)。
    # (0,1)：w=(0,100)，m=(150,200)，y∈[50,350] ⇒ s∈[−3/2,3/2]。
    # (0,2)：w=(200,200)，m=(200,100)，(150,50) ⇒ s=−1/4；對 z=(200,200)：A=−10000，B=40000 ⇒ s≤−1/4。
    # (0,3)：w=(−200,200)，m=(200,300)，(150,350) ⇒ s=1/4，ray 往 +w ⇒ s≥1/4。
    # (1,2)：w=(200,100)，m=(250,100)，(150,50) ⇒ s=−1/2，(450,200) ⇒ s=1。
    # (1,3)：w=(−200,100)，m=(250,300)，(450,200) ⇒ s=−1，(150,350) ⇒ s=1/2。
    # (2,3)：w=(−400,0)，m=(300,200)，(450,200) ⇒ s=−3/8，ray 往 +x ⇒ s≤−3/8。
    HandVD(
        "r02_b",
        ((100, 200), (200, 200), (300, 0), (300, 400)),
        {
            (0, 1): (F(-3, 2), F(3, 2)),
            (0, 2): (None, F(-1, 4)),
            (0, 3): (F(1, 4), None),
            (1, 2): (F(-1, 2), F(1)),
            (1, 3): (F(-1), F(1, 2)),
            (2, 3): (None, F(-3, 8)),
        },
        frozenset({(F(150), F(50)), (F(150), F(350)), (F(450), F(200))}),
        (0, 2, 3),
    ),
    # 兩點水平：一條完整平分線 x=300。
    HandVD("two_horizontal", ((200, 200), (400, 200)), {(0, 1): (None, None)}, frozenset(), (0, 1)),
    # 三點水平共線：x=200、x=400 兩條完整直線；(0,2) 被中間點擋住。
    HandVD(
        "collinear3",
        ((100, 300), (300, 300), (500, 300)),
        {(0, 1): (None, None), (1, 2): (None, None)},
        frozenset(),
        (0, 2),
    ),
)

HAND_BY_NAME = {vd.name: vd for vd in HAND_VDS}
