# Copyright (c) 2026 NitanCos
# NSYSU Design and Analysis of Algorithms — Term Project: Voronoi Diagram (Divide-and-Conquer)

"""差分測試（規格 v1.2 §0.4、§13 第 2 項）：dcel 與 baseline 的整個事件序列逐項 `==`。

範圍：全部 data/custom、官方 20 組、data/phase2 具名 fixture；3×3 格點的 382 個子集；
混合隨機（共線、共圓、格點、重複點）n≤300，slow 時 n∈{500,1000,2000,3000}；§13.2 對抗性輸入；
public-float-order 的 seed 205 triple（每個 triple 直接當成 3 點輸入，公開 t 的運算順序在此實際被檢驗）。
dcel 不存在時 skip。不帶新參數的呼叫必須符合 Engine protocol。
"""

import pytest

from tests.phase2.differential import assert_same_trace
from tests.phase2.fixtures import (
    FLOAT_TRIPLES,
    FLOAT_TRIPLES_SLOW,
    LARGE_RANDOM_SPECS,
    SMALL_RANDOM_SPECS,
    adversarial_cases,
    all_phase2,
    float_triples,
    grid3_subsets,
    random_case,
)
from tests.support.fixtures import all_custom, official_groups

FIXTURES = all_custom() + official_groups("vd_testdata.in") + all_phase2()


@pytest.mark.parametrize("fixture", FIXTURES, ids=lambda f: f.id)
def test_fixture_events_equal_baseline(dcel, baseline, fixture):
    assert_same_trace(fixture.points, baseline, dcel, label=fixture.id)


@pytest.mark.parametrize("fixture", all_phase2(), ids=lambda f: f.id)
def test_explicit_default_arguments_equal_baseline(dcel, baseline, fixture):
    assert_same_trace(fixture.points, baseline, dcel, label=fixture.id, validate=False, stats=None)


def test_grid3_subsets_equal_baseline(dcel, baseline):
    for index, subset in enumerate(grid3_subsets()):
        assert_same_trace(subset, baseline, dcel, label=f"grid3 子集 #{index}")


@pytest.mark.parametrize("n, seed", SMALL_RANDOM_SPECS)
def test_small_mixed_random_equal_baseline(dcel, baseline, n, seed):
    assert_same_trace(random_case("mixed", n, seed), baseline, dcel, label=f"mixed n={n} seed={seed}")


@pytest.mark.slow
@pytest.mark.parametrize("kind, n, seed", LARGE_RANDOM_SPECS)
def test_large_random_equal_baseline(dcel, baseline, kind, n, seed):
    assert_same_trace(random_case(kind, n, seed), baseline, dcel, label=f"{kind} n={n} seed={seed}")


@pytest.mark.parametrize("name, points", adversarial_cases(slow=False), ids=lambda v: v if isinstance(v, str) else "")
def test_adversarial_equal_baseline(dcel, baseline, name, points):
    assert_same_trace(points, baseline, dcel, label=name)


@pytest.mark.slow
@pytest.mark.parametrize("name, points", adversarial_cases(slow=True), ids=lambda v: v if isinstance(v, str) else "")
def test_large_adversarial_equal_baseline(dcel, baseline, name, points):
    assert_same_trace(points, baseline, dcel, label=name)


def _float_order(dcel, baseline, count):
    for index, triple in enumerate(float_triples(count)):
        assert_same_trace(triple, baseline, dcel, label=f"public-float-order seed 205 #{index}")


def test_public_float_order_triples(dcel, baseline):
    _float_order(dcel, baseline, FLOAT_TRIPLES)


@pytest.mark.slow
def test_public_float_order_triples_full(dcel, baseline):
    _float_order(dcel, baseline, FLOAT_TRIPLES_SLOW)
