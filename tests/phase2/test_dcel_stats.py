# Copyright (c) 2026 NitanCos
# NSYSU Design and Analysis of Algorithms — Term Project: Voronoi Diagram (Divide-and-Conquer)

"""計數門檻（規格 v1.2 §12.2、§13 第 4 項）：每次 merge 檢查 MergeStats。

只以屬性名稱讀取 MergeStats，不 import 該類別。門檻是開發用的回歸偵測，不是有限樣本證明。
另以公開事件交叉核對：size=m、child_edges=E0（BeforeMerge 兩個 child 的 edge 數）、
events=K（len(hp)−1）、certified+a02_deleted＝child pair 在 AfterMerge 中消失的數量。
傳入 stats 不得改變事件序列。dcel 不存在時 skip。
"""

import pytest

from tests.phase2.differential import assert_same_trace
from tests.phase2.fixtures import adversarial_cases, all_phase2, random_case
from tests.support.fixtures import all_custom, official_groups
from voronoi.model import AfterMerge, BeforeMerge

FIELDS = (
    "size", "child_edges", "events", "edges_examined", "certified", "terminal_certified", "a02_deleted",
    "hits", "tie_rotation_steps", "tie_bridge_points", "dead_link_steps", "gap_locate_steps",
    "hit_neighbor_checks", "port_checks", "port_links", "validation_searches",
)
C = 32


def merge_pairs(events):
    pairs, pending = [], None
    for event in events:
        if isinstance(event, BeforeMerge):
            pending = event
        elif isinstance(event, AfterMerge):
            pairs.append((pending, event))
    return pairs


def stats_problems(events, stats, *, validate: bool) -> list[str]:
    merges = merge_pairs(events)
    if len(stats) != len(merges):
        return [f"stats 筆數 {len(stats)} ≠ merge 次數 {len(merges)}"]
    problems = []
    for index, ((before, after), s) in enumerate(zip(merges, stats)):
        missing = [f for f in FIELDS if not hasattr(s, f)]
        if missing:
            problems.append(f"merge {index} 缺少欄位 {missing}")
            continue
        values = {f: getattr(s, f) for f in FIELDS}
        if any(not isinstance(v, int) or v < 0 for v in values.values()):
            problems.append(f"merge {index} 欄位應為非負整數：{values}")
            continue
        m = len(before.left.site_ids) + len(before.right.site_ids)
        e0 = len(before.left.edges) + len(before.right.edges)
        k = len(after.hp) - 1
        child_pairs = {(e.site_a, e.site_b) for e in before.left.edges + before.right.edges}
        kept = child_pairs & {(e.site_a, e.site_b) for e in after.diagram.edges}
        deleted = len(child_pairs) - len(kept)
        checks = [
            (values["size"] == m, f"size={values['size']} ≠ m={m}"),
            (values["child_edges"] == e0, f"child_edges={values['child_edges']} ≠ E0={e0}"),
            (values["events"] == k, f"events={values['events']} ≠ K={k}"),
            (values["edges_examined"] <= C * m, f"edges_examined={values['edges_examined']} > {C}m={C * m}"),
            (values["hit_neighbor_checks"] <= 6 * k, f"hit_neighbor_checks={values['hit_neighbor_checks']} > 6K={6 * k}"),
            (values["tie_rotation_steps"] <= C * m, f"tie_rotation_steps={values['tie_rotation_steps']} > {C}m"),
            (values["port_checks"] <= C * m, f"port_checks={values['port_checks']} > {C}m"),
            (values["port_links"] <= C * m, f"port_links={values['port_links']} > {C}m"),
            (values["dead_link_steps"] <= 2 * (k + 2), f"dead_link_steps={values['dead_link_steps']} > 2(K+2)={2 * (k + 2)}"),
            (values["gap_locate_steps"] <= 2 * e0, f"gap_locate_steps={values['gap_locate_steps']} > 2E0={2 * e0}"),
            (values["certified"] + values["a02_deleted"] == deleted,
             f"certified+a02_deleted={values['certified'] + values['a02_deleted']} ≠ 消失的 child pair 數 {deleted}"),
            (values["terminal_certified"] <= values["certified"], "terminal_certified > certified"),
            (values["hits"] >= k, f"hits={values['hits']} < K={k}（每個事件至少一個命中）"),
            (values["tie_bridge_points"] >= 3 * k, f"tie_bridge_points={values['tie_bridge_points']} < 3K"),
        ]
        if validate:
            checks.append((values["validation_searches"] >= k, f"validation_searches={values['validation_searches']} < K={k}"))
        else:
            checks.append((values["validation_searches"] == 0, f"fast mode 的 validation_searches={values['validation_searches']} ≠ 0"))
        for ok, text in checks:
            if not ok:
                problems.append(f"merge {index}（depth {after.depth}，m={m}，E0={e0}，K={k}）：{text}；stats={values}")
    return problems


def check(dcel, baseline, points, label, *, validate=False):
    stats: list = []
    trace = assert_same_trace(points, baseline, dcel, label=label, validate=validate, stats=stats)
    problems = stats_problems(trace.events, stats, validate=validate)
    assert not problems, f"［{label}］計數檢查失敗：\n  - " + "\n  - ".join(problems[:20])


FIXTURES = all_custom() + official_groups("vd_testdata.in") + all_phase2()


@pytest.mark.parametrize("fixture", FIXTURES, ids=lambda f: f.id)
def test_fixture_stats_within_thresholds(dcel, baseline, fixture):
    check(dcel, baseline, fixture.points, fixture.id)


@pytest.mark.parametrize("name, points", adversarial_cases(slow=False), ids=lambda v: v if isinstance(v, str) else "")
def test_adversarial_stats_within_thresholds(dcel, baseline, name, points):
    check(dcel, baseline, points, name)


@pytest.mark.slow
@pytest.mark.parametrize("name, points", adversarial_cases(slow=True), ids=lambda v: v if isinstance(v, str) else "")
def test_large_adversarial_stats_within_thresholds(dcel, baseline, name, points):
    check(dcel, baseline, points, name)


@pytest.mark.slow
@pytest.mark.parametrize("kind, n", [("mixed", 3000), ("general", 3000)])
def test_large_random_stats_within_thresholds(dcel, baseline, kind, n):
    check(dcel, baseline, random_case(kind, n, 20261019 + n), f"{kind} n={n}")


@pytest.mark.parametrize("fixture", all_phase2(), ids=lambda f: f.id)
def test_validate_mode_counts_shadow_searches(dcel, baseline, fixture):
    check(dcel, baseline, fixture.points, fixture.id, validate=True)
