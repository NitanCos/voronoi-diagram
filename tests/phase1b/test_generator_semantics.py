# Copyright (c) 2026 NitanCos
# NSYSU Design and Analysis of Algorithms — Term Project: Voronoi Diagram (Divide-and-Conquer)

"""Generator 語意（原規格 4.3、第 8.8 項；AMENDMENTS A-05）。

- BeforeMerge／AfterMerge 各 max(n_unique−1, 0) 個（含空輸入）。
- 對所有合法 k：先取 k 個事件再 Run（延續同一 generator），結果與直接 Run 相同。
- 已 yield 的快照之後不會被改變。
- construct 等於耗盡 iter_construct 的 return 值。
- D-02 laziness（slow，需 --run-slow）：第一個 BeforeMerge 的取得時間遠小於完整建構。
"""

import inspect
import time
from functools import lru_cache
from random import Random
from statistics import median

import pytest

from tests.support.engine_checks import run_engine
from tests.support.exact_vd import sorted_unique
from tests.support.fixtures import custom_by_id, general_points, load_custom, official_groups
from tests.support.report import failure, format_points
from tests.support.scipy_oracle import cocircular_delaunay_neighbors
from voronoi.model import AfterMerge, BeforeMerge

FIX = custom_by_id()

COUNT_CASES = [
    ("empty", []),
    ("single", FIX["single"].points),
    ("all-duplicates", FIX["all-duplicates"].points),
    ("triple-duplicate", FIX["a05-triple-duplicate"].points),
    ("duplicates-two-unique", FIX["a05-duplicates-two-unique"].points),
    ("duplicates", FIX["duplicates"].points),
    ("square", FIX["square"].points),
    ("cocircle12", FIX["cocircle12"].points),
    ("sample-b", FIX["sample-b-points"].points),
] + [(f.id, f.points) for f in official_groups()]

STEP_CASES = [
    FIX[name]
    for name in (
        "single",
        "official-two-vertical",
        "r01",
        "r02-b",
        "r02-a-six",
        "square",
        "same-x-group",
        "cocircle12",
        "duplicates",
        "vertical5",
    )
] + load_custom("random_exact.in")[18:20]


def _events(engine, points):
    return run_engine(engine, points).events


@pytest.mark.parametrize("name, points", COUNT_CASES, ids=[c[0] for c in COUNT_CASES])
def test_event_counts_are_unique_points_minus_one(engine, name, points):
    events = _events(engine, points)
    expected = max(len(sorted_unique(points)) - 1, 0)
    before = sum(isinstance(e, BeforeMerge) for e in events)
    after = sum(isinstance(e, AfterMerge) for e in events)
    assert (before, after) == (expected, expected), failure(
        f"{name}：BeforeMerge／AfterMerge 數量應各為 {expected}", points, [f"實際 {before}／{after}"]
    )


def test_iter_construct_returns_a_generator_and_construct_exhausts_it(engine):
    points = list(FIX["r02-a-six"].points)
    generator = engine.iter_construct(points)
    assert inspect.isgenerator(generator)
    first = next(generator)
    assert isinstance(first, BeforeMerge)
    generator.close()
    run = run_engine(engine, points)
    assert engine.construct(points) == run.result


@pytest.mark.parametrize("fixture", STEP_CASES, ids=lambda f: f.id)
def test_step_k_then_run_equals_direct_run(engine, fixture):
    points = list(fixture.points)
    direct = run_engine(engine, points)
    for k in range(len(direct.events) + 1):
        generator = engine.iter_construct(points)
        stepped = [next(generator) for _ in range(k)]
        rest = []
        while True:
            try:
                rest.append(next(generator))
            except StopIteration as stop:
                result = stop.value
                break
        assert stepped + rest == direct.events, failure(
            f"{fixture.id}：先 Step {k} 個事件再 Run，事件序列與直接 Run 不同", points, []
        )
        assert result == direct.result, failure(
            f"{fixture.id}：先 Step {k} 個事件再 Run，最終結果與直接 Run 不同", points,
            [f"直接 Run：{direct.result}", f"Step 後 Run：{result}"],
        )


@pytest.mark.parametrize("fixture", STEP_CASES, ids=lambda f: f.id)
def test_yielded_snapshots_are_never_mutated(engine, fixture):
    run = run_engine(engine, fixture.points, keep_copies=True)
    changed = [i for i, (event, copy) in enumerate(zip(run.events, run.copies)) if event != copy]
    assert not changed, failure(
        f"{fixture.id}：已 yield 的事件之後被改變", fixture.points, [f"事件 index {changed}"]
    )


def test_two_generators_do_not_share_mutable_state(engine):
    a, b = list(FIX["r02-b"].points), list(FIX["square"].points)
    expected_a, expected_b = run_engine(engine, a), run_engine(engine, b)
    ga, gb = engine.iter_construct(a), engine.iter_construct(b)
    events_a, events_b = [], []
    done_a = done_b = False
    while not (done_a and done_b):
        for generator, sink, flag in ((ga, events_a, "a"), (gb, events_b, "b")):
            if (flag == "a" and done_a) or (flag == "b" and done_b):
                continue
            try:
                sink.append(next(generator))
            except StopIteration:
                if flag == "a":
                    done_a = True
                else:
                    done_b = True
    assert events_a == expected_a.events, f"交錯執行兩個 generator 時 {format_points(a)} 的事件改變"
    assert events_b == expected_b.events, f"交錯執行兩個 generator 時 {format_points(b)} 的事件改變"


def test_input_sequence_is_not_modified(engine):
    points = [(300, 100), (100, 300), (300, 100), (200, 200)]
    snapshot = list(points)
    run_engine(engine, points)
    assert points == snapshot


def test_engine_module_exposes_interface(engine):
    """DESIGN.md「Engine 擴充點」：模組層級 iter_construct／construct。"""
    assert callable(engine.iter_construct) and callable(engine.construct)


LAZY_SEED = 153041500
LAZY_N = 1500
LAZY_REPEATS = 3
LAZY_RATIO = 0.2


@lru_cache(maxsize=1)
def laziness_points() -> tuple[tuple[int, int], ...]:
    """固定 seed 的 1500 個相異整數點，移除 Delaunay 相鄰三角形共圓的點直到一般位置（約 1496 點）。"""
    points = general_points(Random(LAZY_SEED), LAZY_N)
    while bad := cocircular_delaunay_neighbors(points):
        points = [p for p in points if p not in bad]
    return tuple(points)


def measure_laziness(engine, points, repeats: int = LAZY_REPEATS) -> tuple[float, float]:
    """回傳 (第一個事件的時間中位數, 完整 construct 的時間中位數)，time.perf_counter 計時。"""
    first, full = [], []
    for _ in range(repeats):
        start = time.perf_counter()
        generator = engine.iter_construct(list(points))
        event = next(generator)
        first.append(time.perf_counter() - start)
        generator.close()
        assert isinstance(event, BeforeMerge), f"第一個事件應為 BeforeMerge，實際 {type(event).__name__}"
        start = time.perf_counter()
        engine.construct(list(points))
        full.append(time.perf_counter() - start)
    return median(first), median(full)


def assert_lazy(engine, points) -> None:
    first, full = measure_laziness(engine, points)
    assert first < LAZY_RATIO * full, (
        f"D-02：取得第一個 BeforeMerge 需 {first:.4f}s，完整 construct {full:.4f}s；"
        f"應 < {LAZY_RATIO} × 完整時間。generator 可能先算完全部事件再回放。"
        f"（點集：Random({LAZY_SEED}) 的 {LAZY_N} 點經共圓剔除後 {len(points)} 點）"
    )


@pytest.mark.slow
def test_d02_first_event_arrives_before_construction_finishes(engine, request):
    """D-02 真正暫停：第一個 BeforeMerge 只需完成第一個葉子 merge 之前的工作。

    量 3 次取中位數，要求 (a) 第一次 next() 取得第一個 BeforeMerge 的時間
    < 0.2 × (b) 完整 construct 的時間。這是必要條件、不是充分證明：
    能檢出「先算完再回放」，但無法證明每個事件之間都真正暫停。
    """
    if request.config.getoption("--reference-engine"):
        pytest.skip(
            "參考 engine 是以暴力參考解產生事件的測試替身，不是 D&C 的真正暫停實作，"
            "D-02 計時對它沒有意義；且 n≈1500 的 O(n³) 參考解耗時過長"
        )
    assert_lazy(engine, laziness_points())
