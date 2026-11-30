# Copyright (c) 2026 NitanCos
# NSYSU Design and Analysis of Algorithms — Term Project: Voronoi Diagram (Divide-and-Conquer)

"""反向測試（規格 v1.2 §13 第 5 項；現在就執行）：baseline 的 incident 檢查數在高度數輸入上超線性成長。

以 monkeypatch 在記憶體中包裝 `baseline._Builder._next_event`，每次呼叫累加
`len(incident[Px]) + len(incident[Py])`，依 merge 範圍分開記錄；不修改 baseline 檔案。
計數定義與 Astra Q8 的 baseline_counts.py 相同，因此可逐項重現其 m=10→202 的表。
這證明 dcel 的 `edges_examined ≤ 32m` 門檻在 baseline 上不成立，門檻測試不是空洞的。
"""

from collections import defaultdict
from math import log

import pytest

from tests.phase2.fixtures import HIGH_DEGREE_KS, high_degree_points
from voronoi.engines import baseline

# Astra Q8（docs/reviews/PHASE2_SPEC_REVIEW_ASTRA.md）：m → 根 merge 的 incident 檢查數。
ASTRA_TABLE = {10: 29, 18: 69, 34: 225, 66: 705, 130: 2619, 202: 6189}


@pytest.fixture
def root_checks(monkeypatch):
    counts: dict[tuple[int, int], int] = defaultdict(int)
    original = baseline._Builder._next_event

    def counting(self, context, px, py, s_cur, cur_witness):
        counts[(context.lo, context.hi)] += len(self.incident[px]) + len(self.incident[py])
        return original(self, context, px, py, s_cur, cur_witness)

    monkeypatch.setattr(baseline._Builder, "_next_event", counting)

    def measure(points) -> int:
        counts.clear()
        baseline.construct(list(points))
        return counts[(0, len(set(points)))]

    return measure


def test_baseline_root_incident_checks_grow_superlinearly(root_checks):
    rows = []
    for k in HIGH_DEGREE_KS:
        points = high_degree_points(k)
        m = len(points)
        rows.append((m, root_checks(points)))
    assert dict(rows) == ASTRA_TABLE, f"計數與 Astra Q8 的表不同：{rows}"
    ratios = [checks / m for m, checks in rows]
    assert all(a < b for a, b in zip(ratios, ratios[1:])), f"檢查數／m 應嚴格遞增：{ratios}"
    assert ratios[-1] >= 5 * ratios[0], f"m=202 的比值應至少是 m=10 的 5 倍：{ratios}"
    (m1, c1), (m2, c2) = rows[-2], rows[-1]
    slope = (log(c2) - log(c1)) / (log(m2) - log(m1))
    assert slope > 1.5, f"最後兩點的 log-log 斜率應 > 1.5（超線性）：{slope:.3f}"
