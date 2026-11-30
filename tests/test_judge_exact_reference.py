# Copyright (c) 2026 NitanCos
# NSYSU Design and Analysis of Algorithms — Term Project: Voronoi Diagram (Divide-and-Conquer)

"""裁判自我測試（正向）：精確參考解、比對器與不變量在手算 VD 及全部測資上的正確性。"""

from fractions import Fraction as F

import pytest

from tests.support.compare import compare_to_reference
from tests.support.exact_vd import (
    angular_order,
    coefficients,
    endpoints,
    exact_edges,
    exact_vertices,
    expected_hull,
    sorted_unique,
)
from tests.support.fixtures import all_custom, custom_by_id, official_groups
from tests.support.hand_vds import HAND_VDS
from tests.support.invariants import check_invariants
from tests.support.mutations import diagram_from_reference
from tests.support.report import failure

FIX = custom_by_id()


@pytest.mark.parametrize("vd", HAND_VDS, ids=lambda vd: vd.name)
def test_exact_reference_equals_hand_computation(vd):
    reference = exact_edges(vd.points)
    assert reference == vd.exact_edges()
    assert exact_vertices(vd.points, reference.values()) == vd.vertices
    assert expected_hull(vd.points, range(len(vd.points))) == vd.hull


@pytest.mark.parametrize("vd", HAND_VDS, ids=lambda vd: vd.name)
def test_hand_diagram_passes_comparator_and_invariants(vd):
    diagram = vd.diagram()
    assert compare_to_reference(diagram) == []
    assert check_invariants(diagram) == []


def test_conftest_diamond_built_independently_passes(diamond_diagram):
    # conftest 的菱形由 Phase 1A 以 float 手工寫成，與 hand_vds 的 s 參數推導互相獨立。
    assert compare_to_reference(diamond_diagram) == []
    assert check_invariants(diamond_diagram) == []


def test_reference_documented_r02b_values():
    points = sorted_unique(FIX["r02-b"].points)
    edge = exact_edges(points)[(0, 1)]
    assert (edge.lo, edge.hi) == (F(-3, 2), F(3, 2))
    assert endpoints(points, edge) == ((150, 50), (150, 350))
    # R03 T3：判側係數保留原符號；(60000,-40000) 不可被正規化成 (-60000,40000)。
    assert coefficients(points[0], points[1], points[2]) == (60000, -40000)
    assert coefficients(points[0], points[1], points[3]) == (60000, 40000)


def test_reference_documented_six_point_tie():
    points = sorted_unique(FIX["r02-a-six"].points)
    reference = exact_edges(points)
    assert (1, 2) not in reference
    q = (F(300), F(300))
    assert endpoints(points, reference[(0, 1)])[1] == q
    assert endpoints(points, reference[(0, 2)])[0] == q
    ties = [k for k, p in enumerate(points) if (p[0] - 300) ** 2 + (p[1] - 300) ** 2 == 10000]
    assert ties == [0, 1, 2, 3]


def test_reference_documented_far_circumcenter():
    points = sorted_unique(FIX["far-circumcenter"].points)
    vertices = exact_vertices(points, exact_edges(points).values())
    assert vertices == {(F(106745393, 2), F(-107101801, 2))}


@pytest.mark.parametrize("name, degree", [("cocircle12", 12), ("cocircle28", 28), ("square", 4), ("corners4", 4)])
def test_reference_cocircular_single_vertex(name, degree):
    points = sorted_unique(FIX[name].points)
    reference = exact_edges(points)
    assert len(reference) == degree
    assert len(exact_vertices(points, reference.values())) == 1
    assert all((e.lo is None) != (e.hi is None) for e in reference.values())


def test_reference_rejects_duplicates_and_non_integers():
    with pytest.raises(ValueError):
        exact_edges([(1, 1), (1, 1)])
    with pytest.raises(ValueError):
        sorted_unique([(1.5, 2)])


def test_expected_hull_degenerate_contracts():
    points = ((100, 100), (200, 200), (300, 300))
    assert expected_hull(points, []) == ()
    assert expected_hull(points, [1]) == (1,)
    assert expected_hull(points, [0, 1, 2]) == (0, 2)
    grid = sorted_unique(FIX["grid3x3"].points)
    # 3×3 格點：只留四角，從 lexical 最小 (100,100) 起正 cross（螢幕上順時針）。
    assert [grid[i] for i in expected_hull(grid, range(9))] == [(100, 100), (500, 100), (500, 500), (100, 500)]


def test_angular_order_is_a_cyclic_order():
    points = ((400, 300), (300, 400), (200, 300), (300, 200))
    order = angular_order((F(300), F(300)), [0, 1, 2, 3], points)
    assert order == [0, 1, 2, 3]


ALL = all_custom() + official_groups()


@pytest.mark.parametrize("fixture", ALL, ids=lambda f: f.id)
def test_invariants_accept_exact_reference_on_every_fixture(fixture):
    """不變量不得誤判正確 VD（含大量共圓、共線、遠端 vertex）；n=200 由 scipy 自我測試涵蓋。"""
    points = sorted_unique(fixture.points)
    if len(points) > 130:
        pytest.skip("n=200 的精確參考解與不變量由 test_judge_scipy_oracle 交叉驗證")
    diagram = diagram_from_reference(points, range(len(points)), exact_edges(points))
    problems = compare_to_reference(diagram) + check_invariants(diagram)
    assert not problems, failure(f"{fixture.id}：裁判誤判正確 VD", fixture.points, problems)
