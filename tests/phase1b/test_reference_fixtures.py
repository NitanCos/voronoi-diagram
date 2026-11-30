# Copyright (c) 2026 NitanCos
# NSYSU Design and Analysis of Algorithms — Term Project: Voronoi Diagram (Divide-and-Conquer)

"""每組測資：每個 AfterMerge 都等於該子集合的精確參考解，並通過不變量與 HP 檢查。

涵蓋原規格第 8.4～8.7 項（依 AMENDMENTS A-04 對 raw edge 檢查）：
data/custom 全部自製測資、官方 vd_testdata.in 全部 20 組、固定 seed 隨機測試；
一般位置的 n=50／200 另與 scipy 裁切後比對（輔助裁判）。
"""

import pytest

from tests.support.engine_checks import assert_run_ok, run_engine
from tests.support.fixtures import all_custom, load_custom, official_groups
from tests.support.report import failure
from tests.support.scipy_oracle import compare_with_scipy

EXACT = [f for f in all_custom() if f.file != "random_scipy.in"] + official_groups("vd_testdata.in")
SCIPY = load_custom("random_scipy.in")


@pytest.mark.parametrize("fixture", EXACT, ids=lambda f: f.id)
def test_every_merge_matches_exact_reference(engine, fixture):
    run = run_engine(engine, fixture.points)
    assert_run_ok(run)


@pytest.mark.parametrize("fixture", SCIPY, ids=lambda f: f.id)
def test_general_position_random_matches_scipy(engine, fixture):
    run = run_engine(engine, fixture.points)
    # n=200 的每層精確比對成本高；每層仍檢查結構、hull、HP 與不變量，最終再做精確與 scipy 比對。
    assert_run_ok(run, exact_every_merge=False, exact_final=len(set(fixture.points)) <= 50)
    diffs = compare_with_scipy(run.result.diagram)
    assert not diffs, failure(f"{fixture.id}：與 scipy 裁切後的 ridge 不符", fixture.points, diffs)


@pytest.mark.parametrize(
    "commented, pure",
    list(zip(official_groups("vd_testdata.in"), official_groups("vd_testdata_pure.in"))),
    ids=lambda f: f.id,
)
def test_official_pure_file_gives_identical_results(engine, commented, pure):
    assert commented.points == pure.points
    assert engine.construct(list(commented.points)) == engine.construct(list(pure.points))
