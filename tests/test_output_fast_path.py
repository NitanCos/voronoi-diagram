# Copyright (c) 2026 NitanCos
# NSYSU Design and Analysis of Algorithms — Term Project: Voronoi Diagram (Divide-and-Conquer)

"""輸出快速路徑（規格 v1.2 §11，P2-D6；Phase 2D-2，非凍結）：新舊實作逐 token 相同。

舊實作 = `output_segments(edges)`（`merge_collinear`，O(E²)）；新實作 = `output_segments(edges, points=...)`
（`merge_collinear_exact`，精確整數直線分組加組內線性串接）。比較兩者的整數線段，以及 `serialize_output` 的文字。
"""

from dataclasses import replace
from math import hypot, inf
from random import Random

import pytest

from tests.phase2.fixtures import adversarial_cases, all_phase2, columns, grid3_subsets, near_collinear_strip, random_case
from tests.support.fixtures import OFFICIAL, all_custom, official_groups, sample_b_points
from voronoi.clip import _chain_safe, merge_collinear, merge_collinear_exact, output_segments
from voronoi.engines import dcel
from voronoi.geometry import EPS
from voronoi.io_formats import OutputDocument, build_output, read_output, serialize_output
from voronoi.model import Edge, VoronoiDiagram


def old_text(diagram: VoronoiDiagram) -> str:
    document = build_output(diagram)
    return serialize_output(OutputDocument(document.points, output_segments(diagram.edges)))


def assert_same_output(diagram: VoronoiDiagram, label: str) -> None:
    old = output_segments(diagram.edges)
    new = output_segments(diagram.edges, points=diagram.points)
    assert new == old, f"［{label}］新舊輸出線段不同：只在舊版 {sorted(set(old) - set(new))[:5]}，只在新版 {sorted(set(new) - set(old))[:5]}"
    assert serialize_output(build_output(diagram)) == old_text(diagram), f"［{label}］輸出文字不同"


def diagram_of(points) -> VoronoiDiagram:
    return dcel.construct(list(points)).diagram


# ---------------------------------------------------------------- fixture 與隨機輸入

FIXTURES = all_custom() + official_groups("vd_testdata.in") + all_phase2()


@pytest.mark.parametrize("fixture", FIXTURES, ids=lambda f: f.id)
def test_fixture_output_is_identical(fixture):
    assert_same_output(diagram_of(fixture.points), fixture.id)


@pytest.mark.parametrize("sample", ["sample_a.txt", "sample_b.txt"])
def test_official_samples_output_is_identical(sample):
    points = read_output(OFFICIAL / sample).points if sample == "sample_a.txt" else sample_b_points()
    diagram = diagram_of(points)
    assert_same_output(diagram, sample)


def test_grid3_subsets_output_is_identical():
    for index, subset in enumerate(grid3_subsets()):
        assert_same_output(diagram_of(subset), f"grid3 #{index}")


@pytest.mark.parametrize("kind, n, seed", [(k, n, 31000 + 7 * n + i) for k in ("mixed", "general") for n in (20, 100, 400) for i in range(3)])
def test_random_output_is_identical(kind, n, seed):
    assert_same_output(diagram_of(random_case(kind, n, seed)), f"{kind} n={n} seed={seed}")


@pytest.mark.parametrize("name, points", adversarial_cases(slow=False), ids=lambda v: v if isinstance(v, str) else "")
def test_high_collinearity_output_is_identical(name, points):
    assert_same_output(diagram_of(points), name)


def test_dense_grids_and_columns_output_is_identical():
    cases = [
        ("grid-step-20", [(x, y) for x in range(0, 601, 20) for y in range(0, 601, 20)]),
        ("grid-step-50", [(x, y) for x in range(0, 601, 50) for y in range(0, 601, 50)]),
        ("columns2", columns(Random(3), (150, 450), 120)),
        ("strip-w0", near_collinear_strip(Random(4), 200, 0)),
    ]
    for label, points in cases:
        assert_same_output(diagram_of(points), label)


def test_diagonal_lines_shared_by_different_owners():
    """斜向同線但不同 owners：對 y=x 鏡射的點對 (x, x+60)、(x+60, x)，平分線都在 y=x 上。"""
    points = [p for x in range(20, 521, 50) for p in ((x, x + 60), (x + 60, x))]
    diagram = diagram_of(points)
    keys = {}
    from voronoi.clip import line_key

    for edge in diagram.edges:
        a, b = (tuple(map(int, diagram.points[i])) for i in (edge.site_a, edge.site_b))
        keys.setdefault(line_key(a, b), set()).add((edge.site_a, edge.site_b))
    assert any(len(pairs) >= 3 for pairs in keys.values()), "應有同一直線上至少 3 個不同 owner pair"
    assert_same_output(diagram, "diagonal-shared-lines")


def test_input_order_permutations():
    rng = Random(11)
    for fixture in [f for f in all_custom() if f.case_id in ("grid25", "sample-b-points", "cocircle28", "same-x-columns")]:
        diagram = diagram_of(fixture.points)
        for _ in range(5):
            edges = list(diagram.edges)
            rng.shuffle(edges)
            assert_same_output(replace(diagram, edges=tuple(edges)), f"{fixture.case_id} 打亂順序")


# ---------------------------------------------------------------- 手工 edge：±∞、EPS 門檻、重疊（Astra Q9）

# 這些 site pair 的平分線都是 y=100（a=(x,100−k)、b=(x,100+k)）；F2：u=normalize(J(b−a))=(−1,0)，m=(x,100)。
HAND_POINTS = ((100, 90), (100, 110), (300, 60), (300, 140), (500, 0), (500, 200), (600, 99), (600, 101))


def hand_edge(pair: int, t0: float, t1: float) -> Edge:
    a, b = 2 * pair, 2 * pair + 1
    (xa, ya), (xb, yb) = HAND_POINTS[a], HAND_POINTS[b]
    wx, wy = -(yb - ya), xb - xa
    length = hypot(wx, wy)
    return Edge(a, b, ((xa + xb) / 2, (ya + yb) / 2), (wx / length, wy / length), t0, t1)


def hand_diagram(edges) -> VoronoiDiagram:
    points = tuple((float(x), float(y)) for x, y in HAND_POINTS)
    return VoronoiDiagram(points, tuple(range(len(points))), tuple(edges), ())


def test_astra_q9_positive_overlap_gives_two_segments():
    # 同一 owner pair 的兩段重疊區間 [0,10]、[5,15]：舊版不做一般 union，輸出兩條 E；新版也必須兩條。
    edges = [hand_edge(0, -300.0, -290.0), hand_edge(0, -295.0, -285.0)]
    diagram = hand_diagram(edges)
    assert len(output_segments(diagram.edges)) == 2
    assert_same_output(diagram, "Astra Q9 重疊")


def test_infinite_edges_and_touching_chains():
    # 點 = m + t·u = (x_m − t, 100)。兩端 ±∞ 的 ray、首尾相接的鏈與正長度間隙。
    chain = [
        hand_edge(0, 0.0, inf),  # x ∈ (−∞, 100]
        hand_edge(1, 0.0, 200.0),  # x ∈ [100, 300]，在 100 相接（不同 owners）
        hand_edge(2, -100.0, 0.0),  # x ∈ [500, 600]，與 300 之間有間隙
        hand_edge(3, -inf, 0.0),  # x ∈ [600, +∞)，在 600 相接
    ]
    assert_same_output(hand_diagram(chain), "±∞ 與相接鏈")
    # 同一條線上兩條 ray 方向相反且重疊：不安全的組，退回舊版。
    overlap = [hand_edge(0, -inf, -250.0), hand_edge(3, -inf, 100.0)]
    assert_same_output(hand_diagram(overlap), "±∞ 重疊")


@pytest.mark.parametrize("gap_factor", [0.0, 0.5, 0.999, 1.0, 1.001, 1.5, 2.0, 3.0, 3.5])
def test_eps_threshold_gaps(gap_factor):
    # 兩段同線、不同 owners，間隙恰為 gap_factor·EPS（落在 EPS 門檻附近）。
    gap = gap_factor * EPS
    edges = [hand_edge(1, -100.0, 0.0), hand_edge(2, -200.0, -100.0 - gap)]
    assert_same_output(hand_diagram(edges), f"gap={gap_factor}·EPS")


@pytest.mark.parametrize("length_factor", [0.5, 1.0, 2.0, 3.0, 3.001, 4.0])
def test_tiny_intervals_near_eps(length_factor):
    # 極短區間（長度在 3·EPS 附近）夾在兩段相接區間中間：快速路徑在不安全時應退回舊版，結果仍相同。
    length = length_factor * EPS
    edges = [hand_edge(1, -50.0, 0.0), hand_edge(2, -200.0, -200.0 + length), hand_edge(3, -400.0, -200.0)]
    diagram = hand_diagram(edges)
    assert_same_output(diagram, f"length={length_factor}·EPS")


def test_overlapping_same_endpoint_is_order_sensitive_in_old_and_still_equal():
    # 舊版在「多段共享端點又重疊」時結果依處理順序而定；快速路徑在這種組退回舊版，故任何順序都相同。
    base = [hand_edge(1, -50.0, 0.0), hand_edge(2, -200.0, -100.0), hand_edge(3, -300.0, -100.0)]
    rng = Random(5)
    for _ in range(6):
        edges = list(base)
        rng.shuffle(edges)
        assert_same_output(hand_diagram(edges), "共享端點重疊")


def test_chain_safe_condition():
    assert _chain_safe([(0.0, 1.0), (1.0, 2.0), (2.0 + 5 * EPS, 3.0)])
    assert not _chain_safe([(0.0, 10.0), (5.0, 15.0)])  # 正長度重疊
    assert not _chain_safe([(0.0, 2 * EPS)])  # 極短
    assert _chain_safe([(-inf, 0.0), (0.0, inf)])


def test_without_points_uses_the_old_implementation(monkeypatch):
    diagram = diagram_of(named_points("cell-reentry-two-cuts"))
    calls = []
    import voronoi.clip as clip

    original = clip.merge_collinear_exact
    monkeypatch.setattr(clip, "merge_collinear_exact", lambda *a, **k: calls.append(1) or original(*a, **k))
    output_segments(diagram.edges)
    assert not calls
    output_segments(diagram.edges, points=diagram.points)
    assert calls


def test_exact_path_returns_same_line_intervals_as_old():
    diagram = diagram_of(named_points("same-coordinate-different-child-vertex"))
    assert sorted(merge_collinear_exact(diagram.edges, diagram.points), key=repr) == sorted(merge_collinear(diagram.edges), key=repr)


def named_points(case_id):
    from tests.phase2.fixtures import named

    return named()[case_id].points


def _count_fallbacks(monkeypatch):
    import voronoi.clip as clip

    calls = []
    original = clip.merge_collinear
    monkeypatch.setattr(clip, "merge_collinear", lambda edges: calls.append(1) or original(edges))
    return calls


def test_fallback_is_used_only_for_unsafe_groups(monkeypatch):
    calls = _count_fallbacks(monkeypatch)
    for fixture in all_custom()[:40] + all_phase2():
        diagram = diagram_of(fixture.points)
        merge_collinear_exact(diagram.edges, diagram.points)
    assert not calls, "合法 VD 的 edge 不應觸發退回舊版"
    overlap = hand_diagram([hand_edge(0, -300.0, -290.0), hand_edge(0, -295.0, -285.0)])
    merge_collinear_exact(overlap.edges, overlap.points)
    tiny = hand_diagram([hand_edge(1, -50.0, 0.0), hand_edge(2, -200.0, -200.0 + EPS)])
    merge_collinear_exact(tiny.edges, tiny.points)
    assert len(calls) == 2, "重疊與極短區間的組應各退回舊版一次"
