# Copyright (c) 2026 NitanCos
# NSYSU Design and Analysis of Algorithms — Term Project: Voronoi Diagram (Divide-and-Conquer)

"""裁判自我測試：engine 驗收工具（engine_checks 與 tests/phase1b 的斷言）本身的正確性。

以 tests/support/reference_engine（暴力參考解的測試替身，不是 D&C）為「正確 engine」，
再對它的事件流做各種破壞，確認驗收工具會判定失敗，且訊息含重現點集與 merge 位置。
本檔不 import voronoi.engines，不會 skip。
"""

import time
from dataclasses import replace
from types import SimpleNamespace

import pytest

from tests.phase1b import test_amendments, test_generator_semantics, test_output_samples
from tests.support import reference_engine
from tests.support.engine_checks import check_run, run_engine
from tests.support.fixtures import custom_by_id, load_custom
from tests.support.mutations import all_mutations
from tests.support.scipy_oracle import cocircular_delaunay_neighbors
from voronoi.model import AfterMerge, BeforeMerge, VoronoiDiagram

FIX = custom_by_id()


def fake_engine(event_hook=None, result_hook=None, validate=True):
    """包裝參考替身；event_hook(index, event) 可回傳替換事件、None（刪除）或 list（插入）。"""

    def iter_construct(points):
        generator = reference_engine.iter_construct(points) if validate else _unvalidated(points)
        index = 0
        while True:
            try:
                event = next(generator)
            except StopIteration as stop:
                result = stop.value
                return result_hook(result) if result_hook else result
            out = event_hook(index, event) if event_hook else event
            index += 1
            if out is None:
                continue
            yield from (out if isinstance(out, list) else [out])

    def construct(points):
        generator = iter_construct(points)
        while True:
            try:
                next(generator)
            except StopIteration as stop:
                return stop.value

    return SimpleNamespace(iter_construct=iter_construct, construct=construct)


def _unvalidated(points):
    clean = [(min(max(int(x) if x == x and abs(x) != float("inf") else 0, 0), 600),
              min(max(int(y) if y == y and abs(y) != float("inf") else 0, 0), 600)) for x, y in points]
    result = yield from reference_engine.iter_construct(clean)
    return replace(result, input_points=tuple(points))


CASES = ["r02-b", "r02-a-six", "cocircle12", "same-x-group", "vertical4"]


@pytest.mark.parametrize("name", CASES)
def test_reference_engine_passes_all_run_checks(name):
    run = run_engine(reference_engine, FIX[name].points)
    assert check_run(run) == []


def _problems(engine, name="r02-a-six"):
    return check_run(run_engine(engine, FIX[name].points))


def _last_after(events):
    return max(i for i, e in enumerate(events) if isinstance(e, AfterMerge))


def _swap_first_pair():
    held = {}

    def hook(i, e):
        if i == 0:
            held["before"] = e
            return []
        return [e, held["before"]] if i == 1 else e

    return hook


def _zero_length_hp(i, e):
    if i != 9:
        return e
    first = e.hp[0]
    return replace(e, hp=(first, replace(first, t0=first.t1), *e.hp[1:]))


STRUCTURE_BREAKS = {
    "drop-last-after": lambda: (lambda i, e: None if i == 9 else e),
    "swap-before-after": _swap_first_pair,
    "wrong-depth": lambda: (lambda i, e: replace(e, depth=e.depth + 1) if i == 2 else e),
    "wrong-split": lambda: (
        lambda i, e: replace(e, split=replace(e.split, right_site=e.split.right_site + 1)) if i == 4 else e
    ),
    "hp-reversed": lambda: (
        lambda i, e: replace(e, hp=tuple(reversed(e.hp))) if isinstance(e, AfterMerge) and len(e.hp) > 1 else e
    ),
    "hp-dropped-segment": lambda: (
        lambda i, e: replace(e, hp=e.hp[1:]) if isinstance(e, AfterMerge) and len(e.hp) > 1 else e
    ),
    "hp-zero-length": lambda: _zero_length_hp,
    "points-not-shared": lambda: (
        lambda i, e: replace(e, diagram=replace(e.diagram, points=tuple(list(e.diagram.points)))) if i == 9 else e
    ),
    "edges-as-list": lambda: (
        lambda i, e: replace(e, diagram=replace(e.diagram, edges=list(e.diagram.edges))) if i == 9 else e
    ),
    "hull-reversed": lambda: (
        lambda i, e: replace(e, diagram=replace(e.diagram, hull=tuple(reversed(e.diagram.hull)))) if i == 9 else e
    ),
    "before-left-stale": lambda: (lambda i, e: replace(e, left=replace(e.left, edges=())) if i == 8 else e),
}


@pytest.mark.parametrize("kind", list(STRUCTURE_BREAKS))
def test_structure_breaks_are_detected(kind):
    # r02-a-six：6 點、5 次 merge、10 個事件；index 8／9 為根 merge 的 Before／After。
    problems = _problems(fake_engine(STRUCTURE_BREAKS[kind]()))
    assert problems, f"{kind} 未被偵測"


def test_result_breaks_are_detected():
    dedup = fake_engine(result_hook=lambda r: replace(r, input_points=tuple(sorted(set(r.input_points)))))
    assert check_run(run_engine(dedup, FIX["duplicates"].points))
    stale = fake_engine(result_hook=lambda r: replace(r, diagram=replace(r.diagram, edges=r.diagram.edges[1:])))
    assert check_run(run_engine(stale, FIX["r02-b"].points))


def _mutated_first_after(mutant):
    """把第一個 AfterMerge 的 diagram 換成突變版本，並同步之後引用它的 BeforeMerge。"""
    state = {}

    def hook(i, e):
        if isinstance(e, AfterMerge) and "old" not in state and e.diagram.edges:
            state["old"], state["new"] = e.diagram, mutant(e.diagram)
            return replace(e, diagram=state["new"])
        if isinstance(e, BeforeMerge) and "old" in state:
            for side in ("left", "right"):
                if getattr(e, side) == state["old"]:
                    e = replace(e, **{side: state["new"]})
        return e

    return fake_engine(hook)


@pytest.mark.parametrize("name", ["r02-a-six", "cocircle12", "same-x-group"])
def test_every_mutation_of_an_intermediate_merge_is_reported_with_its_location(name):
    points = FIX[name].points
    first_diagram = next(e for e in run_engine(reference_engine, points).events if isinstance(e, AfterMerge)).diagram
    kinds = set()
    for kind, description, mutated in all_mutations(first_diagram):
        engine = _mutated_first_after(lambda d, m=mutated: m)
        problems = check_run(run_engine(engine, points))
        assert problems, f"{name}：中間 merge 的突變「{description}」未被偵測"
        assert "第 0 次 merge" in problems[0] and "重現點集" in problems[0], problems[0]
        kinds.add(kind)
    assert kinds == {"delete", "extend", "ray_to_line", "swap_sites", "add"} or len(first_diagram.edges) == 1


def _broken_r02b_edge(result):
    """模擬符號陷阱：把 R-02 B 的 x=150 edge 改成錯誤的一側 (−inf, −150]。"""
    edges = tuple(
        replace(e, t0=float("-inf"), t1=e.t0) if (e.site_a, e.site_b) == (0, 1) and e.t0 != float("-inf") else e
        for e in result.diagram.edges
    )
    return replace(result, diagram=replace(result.diagram, edges=edges))


def test_sign_trap_tests_fail_on_wrong_side():
    engine = fake_engine(result_hook=_broken_r02b_edge)
    owners, ends = ((100, 200), (200, 200)), ((150, 50), (150, 350))
    with pytest.raises(AssertionError, match="符號陷阱 \\(1\\)"):
        test_amendments.test_a03_sign_trap_event_key_denominator_normalization(engine, "r02-b", "identity", owners, ends)
    with pytest.raises(AssertionError, match="符號陷阱 \\(2\\)"):
        test_amendments.test_a03_sign_trap_side_coefficients_keep_raw_sign(engine, "r02-b", "identity")
    with pytest.raises(AssertionError):
        test_amendments.test_a02_touched_edge_accumulates_both_truncations(engine, "r02-b", "identity", owners, ends)


def test_representative_deletion_test_fails_when_wrong_side_edge_is_kept():
    points = FIX["a03-representative-deletion"].points
    full = run_engine(reference_engine, points).result.diagram

    def keep_extra(result):
        # 把根 merge 前左圖中應被刪除的 edge 加回最終結果。
        left = next(e for e in run_engine(reference_engine, points).events
                    if isinstance(e, BeforeMerge) and e.depth == 0).left
        extra = next(e for e in left.edges if (e.site_a, e.site_b) == (1, 2))
        return replace(result, diagram=replace(full, edges=(*full.edges, extra)))

    with pytest.raises(AssertionError, match="符號陷阱 \\(2\\)"):
        test_amendments.test_a03_sign_trap_side_coefficients_keep_raw_sign(
            fake_engine(result_hook=keep_extra), "a03-representative-deletion", "identity"
        )


def test_domain_error_test_fails_without_validation():
    engine = fake_engine(validate=False)
    with pytest.raises(pytest.fail.Exception):
        test_amendments.test_a03_input_domain_error(engine, [(1, 1), (2, 2), (1.5, 3)], 2, "1.5")


def test_step_k_test_fails_for_nondeterministic_engine():
    calls = {"n": 0}

    def hook(i, e):
        calls["n"] += 1
        if calls["n"] > 12 and isinstance(e, AfterMerge) and e.depth == 0:
            return replace(e, hp=tuple(reversed(e.hp)))
        return e

    with pytest.raises(AssertionError):
        test_generator_semantics.test_step_k_then_run_equals_direct_run(fake_engine(hook), FIX["r02-b"])


def test_snapshot_mutation_test_detects_in_place_changes():
    held = {}

    def hook(i, e):
        if isinstance(e, AfterMerge) and "edges" not in held:
            held["edges"] = list(e.diagram.edges)
            return replace(e, diagram=replace(e.diagram, edges=held["edges"]))
        if "edges" in held:
            held["edges"].pop()  # 就地修改已 yield 的快照
        return e

    with pytest.raises(AssertionError):
        test_generator_semantics.test_yielded_snapshots_are_never_mutated(fake_engine(hook), FIX["r02-b"])


def test_event_count_test_fails_for_extra_event():
    engine = fake_engine(lambda i, e: [e, e] if i == 0 else e)
    with pytest.raises(AssertionError):
        test_generator_semantics.test_event_counts_are_unique_points_minus_one(engine, "square", FIX["square"].points)


def test_output_sample_test_fails_for_wrong_floor():
    def shift(result):
        # 模擬求交殘差：整數 vertex 150 變成 150 − 1e-6，floor 後少 1。
        edges = tuple(replace(e, m=(e.m[0] - 1e-6, e.m[1])) for e in result.diagram.edges)
        return replace(result, diagram=replace(result.diagram, edges=edges))

    with pytest.raises(AssertionError):
        test_output_samples.test_integer_vertices_and_merged_lines_in_output(
            fake_engine(result_hook=shift), "square",
            ["P 100 100", "P 100 200", "P 200 100", "P 200 200", "E 0 150 600 150", "E 150 0 150 600"],
        )


def test_scipy_test_detects_wrong_final_diagram():
    from tests.phase1b import test_reference_fixtures

    fixture = load_custom("random_scipy.in")[0]
    engine = fake_engine(result_hook=lambda r: replace(r, diagram=replace(r.diagram, edges=r.diagram.edges[:-1])))
    with pytest.raises(AssertionError):
        test_reference_fixtures.test_general_position_random_matches_scipy(engine, fixture)


def test_empty_diagram_check():
    broken = fake_engine(result_hook=lambda r: replace(r, diagram=VoronoiDiagram((), (), (), (0,))))
    with pytest.raises(AssertionError):
        test_amendments.test_a05_empty_input_returns_empty_result_without_events(broken)


def _timed_engine(lazy: bool, per_event: float = 0.01):
    """不看輸入、只模擬時間行為的假 engine：lazy 每事件才計算；eager 先算完再回放。"""
    events = [e for e in run_engine(reference_engine, FIX["r02-a-six"].points).events]
    result = reference_engine.construct(FIX["r02-a-six"].points)

    def iter_construct(points):
        if not lazy:
            time.sleep(per_event * len(events))
        for event in events:
            if lazy:
                time.sleep(per_event)
            yield event
        return result

    def construct(points):
        generator = iter_construct(points)
        while True:
            try:
                next(generator)
            except StopIteration as stop:
                return stop.value

    return SimpleNamespace(iter_construct=iter_construct, construct=construct)


def test_laziness_check_accepts_lazy_engine():
    test_generator_semantics.assert_lazy(_timed_engine(lazy=True), [(0, 0)])


def test_laziness_check_rejects_compute_then_replay_engine():
    with pytest.raises(AssertionError, match="D-02"):
        test_generator_semantics.assert_lazy(_timed_engine(lazy=False), [(0, 0)])


def test_laziness_points_are_general_position():
    points = test_generator_semantics.laziness_points()
    assert 1400 <= len(points) <= 1500
    assert len(set(points)) == len(points) and all(0 <= v <= 600 for p in points for v in p)
    assert cocircular_delaunay_neighbors(points) == set()
