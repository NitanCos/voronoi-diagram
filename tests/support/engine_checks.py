# Copyright (c) 2026 NitanCos
# NSYSU Design and Analysis of Algorithms — Term Project: Voronoi Diagram (Divide-and-Conquer)

"""執行 engine 並檢查整個事件序列；engine 模組由呼叫端傳入，本模組不 import engine。

Engine 介面（DESIGN.md「Engine 擴充點」）：模組層級函式
`iter_construct(points) -> Generator[Event, None, VoronoiResult]` 與
`construct(points) -> VoronoiResult`。

事件序列契約（原規格 4.1、4.3；AMENDMENTS A-05）：
- 去重 lexical 排序一次後，遞迴 [lo, hi) 以 mid=(lo+hi)//2 對半；只有單點 base case。
- 每次 merge 先完成左右遞迴，再 yield BeforeMerge，計算後 yield AfterMerge；
  因此事件嚴格依「後序」交替 B、A，數量各 max(n_unique−1, 0)。
- 根 depth 為 0；BeforeMerge.split = SplitPosition(mid−1, mid)。
"""

import copy
from collections.abc import Sequence
from dataclasses import dataclass
from math import isfinite

from tests.support.compare import compare_to_reference
from tests.support.exact_vd import as_int_points, expected_hull, sorted_unique
from tests.support.invariants import check_hp, check_invariants, check_snapshot_types
from tests.support.report import failure, format_points, merge_context
from voronoi.model import AfterMerge, BeforeMerge, SplitPosition, VoronoiDiagram, VoronoiResult


@dataclass
class Run:
    points: tuple
    events: list
    copies: list
    result: VoronoiResult


def run_engine(engine, points: Sequence, *, keep_copies: bool = False) -> Run:
    """耗盡 iter_construct；engine 拋例外時改為附點集的 AssertionError。"""
    events: list = []
    copies: list = []
    generator = engine.iter_construct(list(points))
    try:
        while True:
            event = next(generator)
            events.append(event)
            if keep_copies:
                copies.append(copy.deepcopy(event))
    except StopIteration as stop:
        result = stop.value
    except Exception as error:
        raise AssertionError(
            failure(
                f"engine 在第 {len(events)} 個事件之後拋出 {type(error).__name__}: {error}",
                points,
                [],
            )
        ) from error
    return Run(tuple(points), events, copies, result)


def expected_merges(n: int) -> list[tuple[int, int, int, int]]:
    """(lo, mid, hi, depth)，依實際執行順序（後序）。"""
    order: list[tuple[int, int, int, int]] = []

    def visit(lo: int, hi: int, depth: int) -> None:
        if hi - lo <= 1:
            return
        mid = (lo + hi) // 2
        visit(lo, mid, depth + 1)
        visit(mid, hi, depth + 1)
        order.append((lo, mid, hi, depth))

    visit(0, n, 0)
    return order


def _leaf(points, site: int) -> VoronoiDiagram:
    return VoronoiDiagram(points, (site,), (), (site,))


def check_run(
    run: Run,
    *,
    exact_every_merge: bool = True,
    exact_final: bool = True,
    invariants_every_merge: bool = True,
) -> list[str]:
    """回傳問題清單（每項已含 merge 位置）；空清單表示通過。"""
    problems: list[str] = []
    unique = sorted_unique(run.points)
    n = len(unique)
    result = run.result
    if not isinstance(result, VoronoiResult):
        return [f"generator 的 return 值必須是 VoronoiResult，實際 {type(result).__name__}"]
    final = result.diagram
    if tuple(tuple(p) for p in result.input_points) != tuple(tuple(p) for p in run.points):
        problems.append(f"input_points 應保留原始順序與重複點：預期 {run.points}，實際 {result.input_points}")
    try:
        final_points = as_int_points(final.points)
    except ValueError as error:
        return problems + [f"最終 points 不是整數值：{error}"]
    if final_points != unique:
        problems.append(f"points 應為去重 lexical 排序的全域表：預期 {unique}，實際 {final.points}")
        return problems
    if tuple(final.site_ids) != tuple(range(n)):
        problems.append(f"最終 site_ids 應為 0..{n - 1}：實際 {final.site_ids}")
    problems.extend(f"最終 diagram：{m}" for m in check_snapshot_types(final))

    merges = expected_merges(n)
    expected_kinds = [kind for _ in merges for kind in (BeforeMerge, AfterMerge)]
    kinds = [type(event) for event in run.events]
    if kinds != expected_kinds:
        problems.append(
            f"事件序列應為 {len(merges)} 組交替的 BeforeMerge/AfterMerge（共 {len(expected_kinds)} 個），"
            f"實際 {[k.__name__ for k in kinds]}"
        )
        return problems

    produced: dict[tuple[int, int], VoronoiDiagram] = {}
    for index, (lo, mid, hi, depth) in enumerate(merges):
        before: BeforeMerge = run.events[2 * index]
        after: AfterMerge = run.events[2 * index + 1]
        left_ids, right_ids = tuple(range(lo, mid)), tuple(range(mid, hi))
        where = merge_context(index, depth, left_ids, right_ids, unique)
        local: list[str] = []
        if before.depth != depth or after.depth != depth:
            local.append(f"depth 應為 {depth}：BeforeMerge {before.depth}，AfterMerge {after.depth}")
        if tuple(before.left.site_ids) != left_ids or tuple(before.right.site_ids) != right_ids:
            local.append(
                f"左右子集合應為 {left_ids} / {right_ids}，實際 {before.left.site_ids} / {before.right.site_ids}"
            )
        if before.split != SplitPosition(mid - 1, mid):
            local.append(f"split 應為 SplitPosition({mid - 1}, {mid})，實際 {before.split}")
        if tuple(after.diagram.site_ids) != tuple(range(lo, hi)):
            local.append(f"merge 後 site_ids 應為 {tuple(range(lo, hi))}，實際 {after.diagram.site_ids}")
        for name, snapshot in (("left", before.left), ("right", before.right), ("merged", after.diagram)):
            if snapshot.points is not final.points:
                local.append(f"{name} 快照的 points 必須與最終結果共享同一 tuple（F1）")
            local.extend(f"{name} 快照：{m}" for m in check_snapshot_types(snapshot))
        for name, child, ids in (("left", before.left, left_ids), ("right", before.right, right_ids)):
            want = produced.get((ids[0], ids[-1] + 1)) if len(ids) > 1 else _leaf(final.points, ids[0])
            if want is not None and child != want:
                local.append(
                    f"BeforeMerge.{name} 應等於該子集合先前 merge（或單點 leaf）的結果；"
                    f"預期 {want}，實際 {child}"
                )
        if local:
            problems.append(failure("merge 結構錯誤", run.points, local, context=where))
            continue
        diagram = after.diagram
        hull = expected_hull(unique, diagram.site_ids)
        if tuple(diagram.hull) != hull:
            local.append(f"hull 應為 {hull}（A-05：lexical 最小點起、正 cross、不重複起點），實際 {diagram.hull}")
        local.extend(check_hp(after.hp, left_ids, right_ids, diagram))
        is_root = index == len(merges) - 1
        if exact_every_merge or (exact_final and is_root):
            local.extend(compare_to_reference(diagram))
        if invariants_every_merge or is_root:
            local.extend(check_invariants(diagram))
        if local:
            problems.append(failure("merge 結果與精確參考解／不變量不符", run.points, local, context=where))
        produced[(lo, hi)] = diagram

    if merges:
        if final != run.events[-1].diagram:
            problems.append("最終結果應等於最後一個 AfterMerge 的 diagram")
    else:
        expected = VoronoiDiagram(final.points, tuple(range(n)), (), tuple(range(n)))
        if final != expected:
            problems.append(f"沒有 merge 時（空輸入或單一 site）結果應為 {expected}，實際 {final}")
    return problems


def assert_run_ok(run: Run, **options) -> None:
    problems = check_run(run, **options)
    assert not problems, "\n\n".join(
        [f"共 {len(problems)} 項問題；重現點集 {format_points(run.points)}", *problems]
    )


def segment_endpoints(edge) -> tuple:
    """回傳 (起點, 終點) float；無界端為 None。"""
    start = (edge.m[0] + edge.t0 * edge.u[0], edge.m[1] + edge.t0 * edge.u[1]) if isfinite(edge.t0) else None
    end = (edge.m[0] + edge.t1 * edge.u[0], edge.m[1] + edge.t1 * edge.u[1]) if isfinite(edge.t1) else None
    return start, end
