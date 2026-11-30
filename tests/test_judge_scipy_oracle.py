# Copyright (c) 2026 NitanCos
# NSYSU Design and Analysis of Algorithms — Term Project: Voronoi Diagram (Divide-and-Conquer)

"""裁判自我測試：scipy oracle（輔助比對）與精確參考解互相交叉驗證，並能偵測破壞。"""

import pytest

from tests.support.exact_vd import exact_edges, sorted_unique
from tests.support.fixtures import custom_by_id, load_custom, official_groups
from tests.support.hand_vds import HAND_BY_NAME
from tests.support.invariants import check_invariants
from tests.support.mutations import all_mutations, diagram_from_reference
from tests.support.report import failure
from tests.support.scipy_oracle import (
    SEGMENT_TOL,
    compare_clipped,
    compare_with_scipy,
    general_position_problem,
)

FIX = custom_by_id()
GENERAL = [f for f in load_custom("random_scipy.in") + official_groups()
           if general_position_problem(sorted_unique(f.points)) is None]


@pytest.mark.parametrize("fixture", GENERAL, ids=lambda f: f.id)
def test_exact_reference_agrees_with_scipy_in_general_position(fixture):
    points = sorted_unique(fixture.points)
    diagram = diagram_from_reference(points, range(len(points)), exact_edges(points))
    diffs = compare_with_scipy(diagram)
    if len(points) > 130:
        diffs += check_invariants(diagram)
    assert not diffs, failure(f"{fixture.id}：精確參考解與 scipy 不一致", fixture.points, diffs)


def test_general_position_files_are_general():
    for fixture in load_custom("random_scipy.in"):
        assert general_position_problem(sorted_unique(fixture.points)) is None


@pytest.mark.parametrize("name", ["square", "cocircle12", "vertical4"])
def test_degenerate_inputs_are_rejected_for_scipy(name):
    assert general_position_problem(sorted_unique(FIX[name].points)) is not None


@pytest.mark.parametrize("name", ["diamond", "right_isosceles", "cocircle_scalene"])
def test_scipy_comparison_detects_mutations_inside_canvas(name):
    """vertex 都在畫布內的手算 VD：五類破壞在裁切後都看得到，scipy 比對須判定失敗。"""
    assert general_position_problem(HAND_BY_NAME[name].points) is None
    diagram = HAND_BY_NAME[name].diagram()
    assert compare_with_scipy(diagram) == []
    missed = [d for _, d, m in all_mutations(diagram) if not compare_with_scipy(m)]
    assert not missed, missed


POINTS_3_6 = {3: (1, 415), 6: (6, 415)}
SCIPY_3_6 = ((3.5, 429.7413793103448), (3.5000000000000004, 404.5))


def test_compare_clipped_accepts_reversed_endpoint_order():
    """(a) 近垂直線段的浮點誤差使 scipy 端點順序反轉（Random(2) n=600 的 pair (3,6)）：仍判定一致。"""
    engine = ((3.5, 404.5), (3.5, 429.7413793103448))
    assert compare_clipped(POINTS_3_6, {(3, 6): SCIPY_3_6}, {(3, 6): engine}) == []
    assert compare_clipped(POINTS_3_6, {(3, 6): SCIPY_3_6}, {(3, 6): SCIPY_3_6}) == []


@pytest.mark.parametrize(
    "engine",
    [
        ((3.5, 404.5), (3.5, 429.75)),  # 一端不同（順序反轉）
        ((3.5, 429.7413793103448), (3.5, 404.5 + 10 * SEGMENT_TOL)),  # 同序、一端略超出容差
        ((3.5 + 10 * SEGMENT_TOL, 404.5), (3.5, 429.7413793103448)),  # 反序、一端略超出容差
        ((3.5, 404.5), (3.5, 404.5 + 25.0)),  # 共線但長度不同
    ],
    ids=["reversed-one-end", "same-order-beyond-tol", "reversed-beyond-tol", "collinear-shorter"],
)
def test_compare_clipped_rejects_different_endpoints(engine):
    """(b) 端點真的不同時，不論端點順序都仍判定不符。"""
    diffs = compare_clipped(POINTS_3_6, {(3, 6): SCIPY_3_6}, {(3, 6): engine})
    assert len(diffs) == 1 and "裁切線段不符" in diffs[0], diffs
