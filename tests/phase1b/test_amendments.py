# Copyright (c) 2026 NitanCos
# NSYSU Design and Analysis of Algorithms — Term Project: Voronoi Diagram (Divide-and-Conquer)

"""AMENDMENTS A-01～A-05 的專屬測試；全部透過 engine 的外部行為（公開事件與結果）驗證。"""

import re
from math import inf, isfinite, nan

import pytest

from tests.support.compare import compare_to_reference
from tests.support.engine_checks import run_engine, segment_endpoints
from tests.support.exact_vd import (
    as_int_points,
    endpoints,
    exact_edges,
    expected_hull,
    sorted_unique,
)
from tests.support.fixtures import DIHEDRAL, all_custom, custom_by_id, official_groups
from tests.support.report import failure
from voronoi.model import AfterMerge, InputDomainError

FIX = custom_by_id()
ORIENTATIONS = ["identity", *DIHEDRAL]
COORD_TOL = 1e-9


def _oriented(base: str, orientation: str):
    return FIX[base].points if orientation == "identity" else FIX[f"{base}~{orientation}"].points


def _map(orientation: str, point):
    return tuple(point) if orientation == "identity" else DIHEDRAL[orientation](*point)


def _edge_for(diagram, p, q):
    points = as_int_points(diagram.points)
    a, b = sorted((points.index(tuple(p)), points.index(tuple(q))))
    found = [e for e in diagram.edges if (e.site_a, e.site_b) == (a, b)]
    return found[0] if found else None


def _same_points(got, want, tol=COORD_TOL):
    return len(got) == len(want) and all(
        any(g is not None and abs(g[0] - w[0]) <= tol and abs(g[1] - w[1]) <= tol for g in got) for w in want
    )


def _root(run) -> AfterMerge:
    return run.events[-1]


def _junctions(hp):
    return [segment_endpoints(e)[1] for e in hp[:-1]]


# ---------------------------------------------------------------- A-01

def test_a01_r01_new_bisector_parameter_is_rebuilt_at_event(engine):
    """R-01：q=(200,200) 在舊線 (0,1) 的 t=100、新線 (0,2) 的 t=0；不可沿用舊參數。"""
    points = FIX["r01"].points
    run = run_engine(engine, points)
    hp = _root(run).hp
    pairs = [(e.site_a, e.site_b) for e in hp]
    details = [f"HP = {hp}"]
    assert pairs == [(0, 1), (0, 2)], failure("A-01：根 merge 的 HP pair 序列應為 [(0,1),(0,2)]", points, details)
    first, second = hp
    assert first.t0 == -inf and first.t1 == pytest.approx(100, abs=COORD_TOL), failure(
        "A-01：第一段應為 (0,1) 平分線 t∈(-inf,100]", points, details
    )
    assert second.t0 == pytest.approx(0, abs=COORD_TOL) and second.t1 == inf, failure(
        "A-01：換線後新線 (0,2) 應從 t=0（q=(200,200)）開始到 +inf，不可沿用舊線的 t=100", points, details
    )
    assert _same_points([segment_endpoints(first)[1], segment_endpoints(second)[0]], [(200, 200)] * 2)


COLLINEAR = [
    f
    for f in all_custom() + official_groups()
    if len(sorted_unique(f.points)) >= 2
    and all(
        (q[0] - p[0]) * (r[1] - p[1]) == (q[1] - p[1]) * (r[0] - p[0])
        for p, q in [sorted_unique(f.points)[:2]]
        for r in sorted_unique(f.points)
    )
]


@pytest.mark.parametrize("fixture", COLLINEAR, ids=lambda f: f.id)
def test_a01_all_collinear_merges_produce_one_full_line(engine, fixture):
    """A-01 入口：upper=lower 時 HP 只有一條完整直線，不尋找有限交點。"""
    run = run_engine(engine, fixture.points)
    problems = []
    for event in run.events:
        if not isinstance(event, AfterMerge):
            continue
        ids = event.diagram.site_ids
        mid = ids[len(ids) // 2]
        hp = event.hp
        if len(hp) != 1 or (hp[0].site_a, hp[0].site_b) != (mid - 1, mid) or (hp[0].t0, hp[0].t1) != (-inf, inf):
            problems.append(f"merge {ids}：HP 應為 [({mid - 1},{mid}) 完整直線]，實際 {hp}")
    assert not problems, failure(f"{fixture.id}：全共線 merge 的 HP", fixture.points, problems)


def test_a01_hp_with_several_turns_stays_continuous(engine):
    points = FIX["a01-hp-turns-three-times"].points
    hp = _root(run_engine(engine, points)).hp
    assert [(e.site_a, e.site_b) for e in hp] == [(1, 3), (1, 4), (1, 2), (0, 2)], failure(
        "A-01：HP pair 序列", points, [f"HP = {hp}"]
    )


# ---------------------------------------------------------------- A-02

def test_a02_same_side_tie_jumps_directly_to_lower_pair(engine):
    """R-02 反例 A：兩個候選同時在 q=(300,300) 命中，HP 直接由 (1,3) 跳到 (2,3)，不產生零長片段。"""
    points = FIX["r02-a-six"].points
    run = run_engine(engine, points)
    hp = _root(run).hp
    details = [f"HP = {hp}"]
    assert [(e.site_a, e.site_b) for e in hp] == [(1, 4), (1, 3), (2, 3), (2, 5)], failure(
        "A-02：根 merge 的 HP pair 序列應為 [(1,4),(1,3),(2,3),(2,5)]", points, details
    )
    assert _same_points(_junctions(hp), [(370, 160), (300, 300), (370, 440)]), failure(
        "A-02：HP 事件點應依序為 (370,160)、(300,300)、(370,440)", points, details
    )
    final = run.result.diagram
    assert _edge_for(final, (240, 220), (240, 380)) is None, failure(
        "A-02：左圖 (240,220)–(240,380) 的右向 ray 在 q 只剩一點，必須刪除", points, [str(final.edges)]
    )
    for other in ((240, 220), (240, 380)):
        edge = _edge_for(final, (200, 300), other)
        assert edge is not None and _same_points(
            [p for p in segment_endpoints(edge) if p is not None], [(300, 300)]
        ), failure(f"A-02：(200,300)–{other} 的向左 ray 應保留並以 q=(300,300) 為端點", points, [str(edge)])


def test_a02_same_child_edge_hit_twice(engine):
    """R-02 反例 B：HP 事件依序 (150,50)、(450,200)、(150,350)，第一、三事件命中同一條左 edge。"""
    points = FIX["r02-b"].points
    hp = _root(run_engine(engine, points)).hp
    details = [f"HP = {hp}"]
    assert [(e.site_a, e.site_b) for e in hp] == [(0, 2), (1, 2), (1, 3), (0, 3)], failure(
        "A-02：根 merge 的 HP pair 序列", points, details
    )
    assert _same_points(_junctions(hp), [(150, 50), (450, 200), (150, 350)]), failure(
        "A-02：HP 事件點", points, details
    )


DOUBLE_HIT = [
    ("r02-b", ((100, 200), (200, 200)), ((150, 50), (150, 350))),
    ("a02-same-edge-twice-wide", ((100, 300), (200, 300)), ((150, 87.5), (150, 512.5))),
]


def _double_hit_cases():
    return [
        pytest.param(base, orientation, owners, ends, id=f"{base}~{orientation}")
        for base, owners, ends in DOUBLE_HIT
        for orientation in ORIENTATIONS
    ]


def _assert_double_hit_interval(engine, base, orientation, owners, ends, title):
    points = _oriented(base, orientation)
    final = run_engine(engine, points).result.diagram
    p, q = (_map(orientation, o) for o in owners)
    want = [_map(orientation, e) for e in ends]
    edge = _edge_for(final, p, q)
    assert edge is not None and _same_points(list(segment_endpoints(edge)), want), failure(
        title, points, [f"edge {p}–{q}：預期端點 {want}", f"實際 {edge}"]
    )


@pytest.mark.parametrize("base, orientation, owners, ends", _double_hit_cases())
def test_a02_touched_edge_accumulates_both_truncations(engine, base, orientation, owners, ends):
    _assert_double_hit_interval(
        engine, base, orientation, owners, ends,
        "A-02：被交兩次的 edge 應累積兩次截斷（touched 不排除第二次候選）",
    )


# ---------------------------------------------------------------- A-03 符號陷阱（學生指定）

@pytest.mark.parametrize("base, orientation, owners, ends", _double_hit_cases())
def test_a03_sign_trap_event_key_denominator_normalization(engine, base, orientation, owners, ends):
    """事件 key 的分母正規化（A-03 第 3 款）。

    被交兩次的 edge，其兩個有限端點由 owners 直線兩側的第三 site 產生：一個原始
    D=2·cross(b−a, c−a) 為負、另一個為正（R-02 B 未變換時分別為 −40000 與 40000）。
    若 D<0 時沒有同時翻轉 N、D，兩端點的交叉相乘比較會反向，區間被誤判為空或倒置，
    最終應保留的 y∈[50,350]（及其各方向變換）就會消失或錯位。
    """
    _assert_double_hit_interval(
        engine, base, orientation, owners, ends,
        "A-03 符號陷阱 (1)：事件 key 分母未正規化會使有限區間錯誤",
    )


SIDE_CASES = [
    pytest.param("r02-b", orientation, id=f"r02-b~{orientation}") for orientation in ORIENTATIONS
] + [
    pytest.param("a03-representative-deletion", orientation, id=f"a03-representative-deletion~{orientation}")
    for orientation in ORIENTATIONS
]


@pytest.mark.parametrize("base, orientation", SIDE_CASES)
def test_a03_sign_trap_side_coefficients_keep_raw_sign(engine, base, orientation):
    """判側係數 (A_z, B_z) 不隨 key 翻號（A-03 第 5 款、A-02 截斷）。

    R-02 B：截斷 x=150 的兩個 opposite site 給出 (A_z,B_z)=(60000,−40000) 與 (60000,40000)；
    若把它們當成 key 一起正規化成 (−60000,40000)，下界 s≥−3/2 會變成上界 s≤−3/2。
    代表點案例：左 edge (150,350)–(200,50) 與右 edge (250,50)–(400,500) 未被 HP 交到、
    須以 sign(A_z·Dr − B_z·Nr) 刪除；各方向變換使 B_z 的兩種符號都出現。
    兩者都以最終 diagram 與精確參考解完全一致來判定。
    """
    points = _oriented(base, orientation)
    final = run_engine(engine, points).result.diagram
    diffs = compare_to_reference(final)
    assert not diffs, failure("A-03 符號陷阱 (2)：判側係數翻號會保留／刪除錯誤的一側", points, diffs)
    if base == "r02-b":
        p, q = (_map(orientation, o) for o in ((100, 200), (200, 200)))
        want = [_map(orientation, e) for e in ((150, 50), (150, 350))]
        edge = _edge_for(final, p, q)
        assert edge is not None and _same_points(list(segment_endpoints(edge)), want), failure(
            "A-03 符號陷阱 (2)：x=150 edge 應保留 y∈[50,350]", points, [str(edge)]
        )
    else:
        for owners in (((150, 350), (200, 50)), ((250, 50), (400, 500))):
            p, q = (_map(orientation, o) for o in owners)
            assert _edge_for(final, p, q) is None, failure(
                f"A-03 符號陷阱 (2)：未被交到的錯誤側 edge {p}–{q} 應由代表點刪除", points, [str(final.edges)]
            )


# ---------------------------------------------------------------- A-03 精度與值域

FAR = [f for f in all_custom() if f.case_id.startswith(("far-circumcenter", "near-collinear", "t1-projection", "max-n", "min-n"))]


@pytest.mark.parametrize("fixture", FAR, ids=lambda f: f.id)
def test_a03_far_vertices_are_exact_after_public_conversion(engine, fixture):
    """畫布外大外心：公開 Edge 的端點與精確值相差 ≤ 1e-6（舊 float 求交誤差約 8.7e-4）。"""
    final = run_engine(engine, fixture.points).result.diagram
    ints = as_int_points(final.points)
    reference = exact_edges(ints)
    problems = []
    for edge in final.edges:
        exact = reference.get((edge.site_a, edge.site_b))
        if exact is None:
            problems.append(f"多出 edge {edge}")
            continue
        for got, want in zip(segment_endpoints(edge), endpoints(ints, exact)):
            if (got is None) != (want is None):
                problems.append(f"edge {edge} 有界性不符：預期 {want}")
            elif got is not None and max(abs(got[0] - float(want[0])), abs(got[1] - float(want[1]))) > 1e-6:
                problems.append(f"edge ({edge.site_a},{edge.site_b}) 端點 {got}，精確 {tuple(map(float, want))}")
    if len(final.edges) != len(reference):
        problems.append(f"edge 數 {len(final.edges)}，精確 {len(reference)}")
    assert not problems, failure("A-03：遠端 vertex 精度", fixture.points, problems)


DOMAIN_ERRORS = [
    ([(1, 1), (2, 2), (1.5, 3)], 2, "1.5"),
    ([(0, 0), (nan, 5)], 1, "nan"),
    ([(inf, 0)], 0, "inf"),
    ([(10, 10), (20, 20), (30, 30), (10, -inf)], 3, "inf"),
    ([(-1, 0)], 0, "-1"),
    ([(5, 5), (0, 601)], 1, "601"),
    ([(600.5, 0), (1, 1)], 0, "600.5"),
    ([(1, 1), (601.0, 3)], 1, "601"),
    ([(1, 1), (2, 2), (3, 3), (4, 4), (5, 5), (6, 0.25)], 5, "0.25"),
]


@pytest.mark.parametrize("points, index, token", DOMAIN_ERRORS, ids=[str(c[0][c[1]]) for c in DOMAIN_ERRORS])
def test_a03_input_domain_error(engine, points, index, token):
    """非有限、非整數、超出 [0,600]：拋 InputDomainError，訊息含違規點與索引；不產生任何事件。"""
    events = []
    with pytest.raises(InputDomainError) as info:
        generator = engine.iter_construct(points)
        for event in generator:
            events.append(event)
    assert not events, f"驗證應在任何 merge 事件之前完成：已產生 {len(events)} 個事件"
    message = str(info.value)
    assert token in message, f"錯誤訊息應包含違規值 {token!r}：{message!r}"
    assert re.search(rf"(?<![\d.]){index}(?![\d.])", message), f"錯誤訊息應包含索引 {index}：{message!r}"
    with pytest.raises(InputDomainError):
        engine.construct(points)


def test_a03_input_domain_error_is_a_value_error_not_format_error():
    from voronoi.io_formats import FormatError

    assert issubclass(InputDomainError, ValueError) and not issubclass(InputDomainError, FormatError)


def test_a03_integer_valued_floats_are_accepted(engine):
    ints = list(FIX["diamond"].points)
    floats = [(float(x), float(y)) for x, y in ints]
    assert run_engine(engine, floats).result.diagram == run_engine(engine, ints).result.diagram


def test_a03_boundary_values_are_accepted(engine):
    points = [(0, 0), (600, 600), (0, 600), (600, 0), (300.0, 0.0)]
    diffs = compare_to_reference(run_engine(engine, points).result.diagram)
    assert not diffs, failure("A-03：[0,600] 邊界值應接受", points, diffs)


# ---------------------------------------------------------------- A-05

def test_a05_empty_input_returns_empty_result_without_events(engine):
    run = run_engine(engine, [])
    assert run.events == []
    diagram = run.result.diagram
    assert tuple(run.result.input_points) == ()
    assert (diagram.points, diagram.site_ids, diagram.edges, diagram.hull) == ((), (), (), ())
    assert engine.construct([]) == run.result


@pytest.mark.parametrize("name", ["single", "all-duplicates", "a05-triple-duplicate", "official-single"])
def test_a05_single_unique_site(engine, name):
    points = FIX[name].points
    run = run_engine(engine, points)
    diagram = run.result.diagram
    assert run.events == []
    assert tuple(map(tuple, run.result.input_points)) == tuple(points)
    assert (diagram.site_ids, diagram.edges, diagram.hull) == ((0,), (), (0,))


HULL_CASES = [
    ("square", (0, 2, 3, 1)),
    ("diamond", (0, 1, 3, 2)),
    ("vertical4", (0, 3)),
    ("diagonal5", (0, 4)),
    ("a05-duplicates-two-unique", (0, 1)),
    ("r02-b", (0, 2, 3)),
    ("collinear-bridge", None),
    ("cocircle28", None),
    ("grid25", None),
]


@pytest.mark.parametrize("name, expected", HULL_CASES, ids=[c[0] for c in HULL_CASES])
def test_a05_hull_contract(engine, name, expected):
    """lexical 最小點起、正 cross（螢幕上順時針）、不重複起點、去共線中點；全共線為兩端點。"""
    points = FIX[name].points
    final = run_engine(engine, points).result.diagram
    want = expected if expected is not None else expected_hull(sorted_unique(points), final.site_ids)
    assert tuple(final.hull) == want, failure("A-05：hull 回傳契約", points, [f"預期 {want}，實際 {final.hull}"])


def test_a05_hull_is_positive_cross_from_lexical_minimum(engine):
    points = FIX["cocircle12-center"].points
    final = run_engine(engine, points).result.diagram
    ints = as_int_points(final.points)
    hull = final.hull
    assert hull[0] == min(final.site_ids, key=lambda i: ints[i])
    for i in range(len(hull)):
        a, b, c = (ints[hull[(i + k) % len(hull)]] for k in range(3))
        assert (b[0] - a[0]) * (c[1] - b[1]) - (b[1] - a[1]) * (c[0] - b[0]) > 0, failure(
            "A-05：hull 相鄰三點必須正 cross（嚴格，無共線中點）", points, [f"hull {hull}"]
        )


def test_finite_values_in_public_edges(engine):
    """公開 Edge 的 m／u 必須有限；t 只能是有限值或 ±inf（A-03 第 6 款）。"""
    for fixture in (FIX["cocircle28"], FIX["grid25"], FIX["far-circumcenter"]):
        for edge in run_engine(engine, fixture.points).result.diagram.edges:
            assert all(isfinite(v) for v in (*edge.m, *edge.u)), edge
            assert edge.t0 == edge.t0 and edge.t1 == edge.t1, edge
