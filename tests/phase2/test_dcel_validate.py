# Copyright (c) 2026 NitanCos
# NSYSU Design and Analysis of Algorithms — Term Project: Voronoi Diagram (Divide-and-Conquer)

"""驗證模式（規格 v1.2 §10.2、§13 第 3 項；AMENDMENTS A-06 第 3 款）。

`validate=True` 在合法輸入上不得拋出例外，事件序列也必須與 baseline 逐項 `==`
（驗證模式只做檢查，不得改變輸出）。驗證模式成本 O(m²)：一般執行限制在 n_unique≤300，
--run-slow 時另加一組 n≈1000 的混合隨機。dcel 不存在時 skip。
"""

import pytest

from tests.phase2.differential import assert_same_trace
from tests.phase2.fixtures import (
    SMALL_RANDOM_SPECS,
    adversarial_cases,
    all_phase2,
    grid3_subsets,
    random_case,
)
from tests.support.fixtures import all_custom, official_groups

VALIDATE_LIMIT = 300
FIXTURES = [
    f for f in all_custom() + official_groups("vd_testdata.in") + all_phase2()
    if len(set(f.points)) <= VALIDATE_LIMIT
]


@pytest.mark.parametrize("fixture", FIXTURES, ids=lambda f: f.id)
def test_fixture_validates_and_equals_baseline(dcel, baseline, fixture):
    assert_same_trace(fixture.points, baseline, dcel, label=fixture.id, validate=True)


def test_grid3_subsets_validate(dcel, baseline):
    for index, subset in enumerate(grid3_subsets()):
        assert_same_trace(subset, baseline, dcel, label=f"grid3 子集 #{index}", validate=True)


@pytest.mark.parametrize("n, seed", SMALL_RANDOM_SPECS)
def test_small_random_validates(dcel, baseline, n, seed):
    assert_same_trace(random_case("mixed", n, seed), baseline, dcel, label=f"mixed n={n} seed={seed}", validate=True)


@pytest.mark.parametrize("name, points", adversarial_cases(slow=False), ids=lambda v: v if isinstance(v, str) else "")
def test_adversarial_validates(dcel, baseline, name, points):
    assert len(set(points)) <= VALIDATE_LIMIT
    assert_same_trace(points, baseline, dcel, label=name, validate=True)


@pytest.mark.slow
def test_mixed_random_n1000_validates(dcel, baseline):
    assert_same_trace(random_case("mixed", 1000, 20261019), baseline, dcel, label="mixed n=1000", validate=True)
