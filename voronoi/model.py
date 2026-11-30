# Copyright (c) 2026 NitanCos
# NSYSU Design and Analysis of Algorithms — Term Project: Voronoi Diagram (Divide-and-Conquer)

"""Engine 共用的資料契約；本模組不進行幾何計算或建構演算法。"""

from collections.abc import Generator, Sequence
from dataclasses import dataclass
from math import inf
from typing import Protocol


type Point = tuple[float, float]
type SiteId = int


class InputDomainError(ValueError):
    """建構入口的點違反 AMENDMENTS A-03 第 1 款的值域（學生決定，2026-10-16）。

    非有限值、非整數值或超出 [0, 600] 的座標須拋出本例外，訊息包含違規的點與
    原始輸入索引；整數值 float（例如 193.0）驗證後轉 int，正常接受。
    本型別只定義契約，驗證由 engine 入口負責；I/O 層的 FormatError 不受影響。
    """


class TopologyDiagnosticError(RuntimeError):
    """Engine 精確拓撲狀態不一致（AMENDMENTS A-01、A-03 第 8 款）。

    例如非終端 pair 無有效前進候選、事件不前進或重複、新 SG 無效、事件圓內有更近
    site、區間次序反向，以及 HP 迴圈超過 4|S|+10。訊息附子問題範圍、相關 site、
    上下 bridge、SG、事件 witness 與 key；不放寬容差、不回傳部分圖。
    """


@dataclass(frozen=True, slots=True)
class Edge:
    """平分線 m + t*u，t ∈ [t0, t1]；u 為單位向量。

    site_a／site_b 索引至本次建構共用的 sorted unique points，且 site_a < site_b。
    設 a=(xa, ya)、b=(xb, yb)，m=((xa+xb)/2, (ya+yb)/2)，
    u = normalize((-(yb-ya), xb-xa))；t 增加方向固定，不可任意反轉。
    HP 的 Px 在 lexical 左側、Py 在右側，故 site_a=Px、site_b=Py，
    u 與 HP 前進方向 v=normalize((-dy, dx)) 相同（d=Py-Px）。
    可表示有限線段、射線或完整直線；不得在遞迴中截到畫布。
    本型別僅定義契約，不自行正規化 u 或驗證幾何不變量。
    """

    site_a: SiteId
    site_b: SiteId
    m: Point
    u: Point
    t0: float = -inf
    t1: float = inf


@dataclass(frozen=True, slots=True)
class VoronoiDiagram:
    """不可變的 VD 快照；所有 tuple 內容亦須為不可變值。

    points 是整次建構共用的全域 site 表（只排序／去重一次）。
    site_ids 是本子問題的 site index；hull 亦使用相同全域 index。
    site→incident edges 索引僅由 engine 內部維護，不是公開快照欄位；
    不為每個子問題快照複製全域長度的索引。points 必須共享同一 tuple，
    快照的其他集合僅包含本子問題資料。
    """

    points: tuple[Point, ...]
    site_ids: tuple[SiteId, ...]
    edges: tuple[Edge, ...]
    hull: tuple[SiteId, ...]


@dataclass(frozen=True, slots=True)
class SplitPosition:
    """Lexical 分割界面兩側的相鄰 site index（不是任意 x 中點）。

    points[left_site] < points[right_site]；即使 x 相同仍以 y 切分。
    GUI 的示意分割線日後由此契約推導，不影響實際點集歸屬。
    """

    left_site: SiteId
    right_site: SiteId


@dataclass(frozen=True, slots=True)
class BeforeMerge:
    """每次 merge 尚未開始時 yield；左右 site 集合見各快照 site_ids。"""

    depth: int
    left: VoronoiDiagram
    right: VoronoiDiagram
    split: SplitPosition


@dataclass(frozen=True, slots=True)
class AfterMerge:
    """Merge 完成後 yield；hp 仍是未截畫布的參數 edge。"""

    depth: int
    hp: tuple[Edge, ...]
    diagram: VoronoiDiagram


type Event = BeforeMerge | AfterMerge


@dataclass(frozen=True, slots=True)
class VoronoiResult:
    """保留原始輸入（含重複與順序）；輸出 P 僅取 diagram.points。"""

    input_points: tuple[Point, ...]
    diagram: VoronoiDiagram


type Construction = Generator[Event, None, VoronoiResult]


class Engine(Protocol):
    """baseline 與未來改良版共用介面；Phase 0 無具體 engine。

    iter_construct 必須真正透過 generator 暫停，並以 return 傳遞結果。
    construct 耗盡同一建構流程，不得另用外部幾何庫替代 D&C。
    """

    def iter_construct(self, points: Sequence[Point]) -> Construction:
        """去重排序一次，逐步產生事件，最終 return VoronoiResult。"""
        ...

    def construct(self, points: Sequence[Point]) -> VoronoiResult:
        """耗盡 generator 並取得 StopIteration.value。"""
        ...
