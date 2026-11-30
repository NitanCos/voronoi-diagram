# Copyright (c) 2026 NitanCos
# NSYSU Design and Analysis of Algorithms — Term Project: Voronoi Diagram (Divide-and-Conquer)

"""Phase 2 dcel engine：DCEL（half-edge）加游標掃描的線性 merge（規格 docs/specs/PHASE2_SPEC.md v1.2）。

模組層級 `iter_construct(points, *, validate=False, stats=None)`／`construct(...)`；不帶新參數時符合
`voronoi.model.Engine`。對任何合法輸入，事件序列與 baseline 逐項 `==`（規格 §0.4）。

- 遞迴、hull、bridge、公開轉接與診斷訊息格式與 baseline 相同；拓撲判定全部以 Python int 精確計算（A-03）。
- 每次 merge：cell 邊界的 live ring 加左右游標（F1 三分法）、局部 tie 收集、刪除 = F1(b) 判定刪除 ∪ A-02 截成
  空或單點（不做 flood、不做代表點刪除）、事件 ports 與缺口規則的手術、兩輪 counting sort 快照。
- 複雜度：每次 merge O(m log max(2, k_max))，整體 O(n log n · log max(2, K))，K 為全域最大事件 tie 大小；
  一般位置（K=3）為 O(n log n)，不限制高階共圓時最壞 O(n log² n)。log K 因子來自 tie 的
  `sorted` 加 `convex_hull`／`bridges`（P2-D10）。
- `validate=True`：每個有限事件做與 baseline 相同的完整候選搜尋與全子問題 incircle 檢查，merge 結束比較
  代表點法的 dead 集合與 §2.6 結構不變量；不一致即拋出 TopologyDiagnosticError，不接手（A-06）。成本 O(m²)。
- `stats`：傳入 list 時，每次 merge append 一筆 `MergeStats`（規格 §12.2）。

實作分布：`_dcel_struct`（記錄與 live ring）、`_dcel_merge`（HP 迴圈）、`_dcel_surgery`（手術）、
`_dcel_validate`（驗證模式）、`_dcel_build`（遞迴、快照、Stats）。
"""

from collections.abc import Sequence

from voronoi.engines._dcel_build import MergeStats, run
from voronoi.model import Construction, Point, VoronoiResult

__all__ = ["MergeStats", "construct", "iter_construct"]


def iter_construct(points: Sequence[Point], *, validate: bool = False, stats: list | None = None) -> Construction:
    """驗證值域並去重排序一次後，回傳逐步產生事件的 generator（return VoronoiResult）。

    值域錯誤在呼叫時即拋出 InputDomainError，不產生任何事件。
    """
    return run(points, validate, stats)


def construct(points: Sequence[Point], *, validate: bool = False, stats: list | None = None) -> VoronoiResult:
    """耗盡 iter_construct，取得 StopIteration.value。"""
    generator = iter_construct(points, validate=validate, stats=stats)
    while True:
        try:
            next(generator)
        except StopIteration as stop:
            return stop.value
