# Copyright (c) 2026 NitanCos
# NSYSU Design and Analysis of Algorithms — Term Project: Voronoi Diagram (Divide-and-Conquer)

"""裁判自我測試（反向／突變）：對正確 VD 做五類破壞，比對器與不變量檢查都必須判定失敗。

五類：刪除一條 edge、把 edge 區間延長、射線改成完整直線、交換 edge 的 site
（同一 edge 的 site_a／site_b 對調，以及兩條 edge 互換 owners）、多加一條不存在的 edge。
基底 VD 為手算 VD 與由精確參考解轉成的 VD（含共圓、共線、同 x、遠端 vertex、隨機）。
"""

from collections import Counter

import pytest

from tests.support.compare import compare_to_reference
from tests.support.exact_vd import exact_edges, sorted_unique
from tests.support.fixtures import custom_by_id, load_custom
from tests.support.hand_vds import HAND_VDS
from tests.support.invariants import check_invariants
from tests.support.mutations import all_mutations, diagram_from_reference

KINDS = {"delete", "extend", "ray_to_line", "swap_sites", "add"}
FIX = custom_by_id()
REFERENCE_BASES = [
    "r02-a-six",
    "cocircle12",
    "same-x-group",
    "grid3x3",
    "far-circumcenter",
    "collinear-bridge",
    "vertical4",
    "duplicates",
]


def _reference_diagram(points):
    unique = sorted_unique(points)
    return diagram_from_reference(unique, range(len(unique)), exact_edges(unique))


BASES = [pytest.param(vd.diagram(), id=f"hand:{vd.name}") for vd in HAND_VDS] + [
    pytest.param(_reference_diagram(FIX[name].points), id=f"ref:{name}") for name in REFERENCE_BASES
] + [pytest.param(_reference_diagram(load_custom("random_exact.in")[20].points), id="ref:random-n16")]


@pytest.mark.parametrize("diagram", BASES)
def test_every_mutation_is_detected_by_comparator_and_invariants(diagram):
    assert compare_to_reference(diagram) == [] and check_invariants(diagram) == []
    missed = []
    kinds = Counter()
    for kind, description, mutated in all_mutations(diagram):
        kinds[kind] += 1
        if not compare_to_reference(mutated):
            missed.append(f"比對器漏判：{description}")
        if not check_invariants(mutated):
            missed.append(f"不變量漏判：{description}")
    assert not missed, "\n".join(missed)
    finite_end = any(e.t0 != float("-inf") or e.t1 != float("inf") for e in diagram.edges)
    pairs = len(diagram.site_ids) * (len(diagram.site_ids) - 1) // 2
    applicable = {"delete", "swap_sites"} | ({"extend"} if finite_end else set())
    if finite_end or len(diagram.edges) < pairs:
        applicable.add("add")
    if any((e.t0 == float("-inf")) != (e.t1 == float("inf")) for e in diagram.edges):
        applicable.add("ray_to_line")
    assert applicable <= set(kinds), f"未產生的突變類別：{applicable - set(kinds)}"


def test_all_five_mutation_kinds_are_exercised():
    seen = set()
    for param in BASES:
        seen |= {kind for kind, _, _ in all_mutations(param.values[0])}
    assert seen == KINDS
