# Copyright (c) 2026 NitanCos
# NSYSU Design and Analysis of Algorithms — Term Project: Voronoi Diagram (Divide-and-Conquer)

"""data/custom 測資本身的檢查：格式、說明、涵蓋範圍與產生方式可重現。"""

from random import Random

import pytest

from tests.support.fixtures import (
    CASE_MARK,
    CUSTOM,
    DIHEDRAL,
    DIHEDRAL_BASES,
    RANDOM_EXACT_SPECS,
    all_custom,
    custom_by_id,
    custom_files,
    general_points,
    load_custom,
    mixed_points,
    sample_b_points,
    transform,
)
from tests.support.scipy_oracle import general_position_problem
from voronoi.io_formats import InputCase, InputStop, read_input

FIX = custom_by_id()

ASTRA_TABLE = [
    "r01", "r02-a-six", "r02-b", "square", "cocircle12", "collinear-bridge", "vertical4",
    "diagonal4", "horizontal4", "same-x-group", "far-circumcenter", "diamond",
    "sample-b-points", "single", "all-duplicates",
]
R03_SETS = [
    "t1-projection", "near-collinear-a", "near-collinear-k50", "near-collinear-k150",
    "near-collinear-k290", "max-n", "min-n", "corner-triangle", "corners4", "grid25", "far-circumcenter",
]
OFFICIAL_COMMENTED = {
    "official-single": [(300, 300)],
    "official-two-horizontal": [(200, 200), (400, 200)],
    "official-two-vertical": [(200, 200), (200, 400)],
}
SPEC_8_6 = [
    "horizontal5", "vertical5", "diagonal5", "anti-diagonal5", "slope-third", "duplicates",
    "duplicates-collinear", "same-x-columns", "plus-shape", "square", "cocircle12",
]
AMENDMENT_FIXTURES = {
    "A-01": ["r01", "a01-two-points-reversed-input", "a01-hp-turns-three-times", "vertical4", "diagonal4"],
    "A-02": ["r02-a-six", "r02-b", "a02-same-edge-twice-wide", "cocircle12"],
    "A-03": ["far-circumcenter", "t1-projection", "near-collinear-a", "grid25", "a03-representative-deletion",
             "a03-integer-vertex-floor", "r02-b~mirror-y"],
    "A-04": ["diamond", "sample-b-points", "square"],
    "A-05": ["single", "all-duplicates", "a05-triple-duplicate", "a05-duplicates-two-unique", "official-single"],
}


def test_every_custom_file_reads_with_official_parser_and_ends_with_zero():
    for name in custom_files():
        items = list(read_input(CUSTOM / name))
        assert items and isinstance(items[-1], InputStop), name
        assert all(isinstance(item, InputCase) for item in items[:-1]), name
        assert len(items) - 1 == len(load_custom(name)), name


def test_every_case_documents_purpose_and_source():
    for fixture in all_custom():
        assert any(n.startswith("用途：") for n in fixture.notes), fixture.id
        assert any(n.startswith("來源：") for n in fixture.notes), fixture.id


def test_case_ids_are_globally_unique():
    ids = [f.case_id for f in all_custom()]
    assert len(ids) == len(set(ids))


@pytest.mark.parametrize("group, ids", [("astra", ASTRA_TABLE), ("r03", R03_SETS), ("spec-8.6", SPEC_8_6)])
def test_required_point_sets_are_present(group, ids):
    missing = [i for i in ids if i not in FIX]
    assert not missing, f"{group} 缺少 {missing}"


def test_astra_table_point_sets_are_exact():
    assert FIX["r02-b"].points == ((100, 200), (200, 200), (300, 0), (300, 400))
    assert FIX["r02-a-six"].points == ((200, 300), (240, 220), (240, 380), (400, 300), (500, 100), (500, 500))
    assert FIX["far-circumcenter"].points == ((0, 0), (300, 299), (599, 597))
    assert sorted(FIX["cocircle12"].points) == sorted(
        [(300 + dx, 300 + dy) for dx, dy in [(100, 0), (-100, 0), (0, 100), (0, -100)]]
        + [(300 + sx * a, 300 + sy * b) for a, b in [(60, 80), (80, 60)] for sx in (1, -1) for sy in (1, -1)]
    )


def test_official_commented_groups_match_source_comments():
    for case_id, points in OFFICIAL_COMMENTED.items():
        assert list(FIX[case_id].points) == points
    raw = (CUSTOM.parent / "official" / "vd_testdata.in").read_bytes().decode("utf-8-sig")
    for line in ("#1\n#300 300", "#2\n#200 200\n#400 200", "#2\n#200 200\n#200 400"):
        assert line in raw.replace("\r\n", "\n")


def test_sample_b_points_copy_matches_official():
    assert FIX["sample-b-points"].points == sample_b_points()
    assert len(sample_b_points()) == 121


@pytest.mark.parametrize("amendment", sorted(AMENDMENT_FIXTURES))
def test_each_amendment_has_fixtures(amendment):
    assert all(i in FIX for i in AMENDMENT_FIXTURES[amendment])


def test_dihedral_variants_are_reproducible():
    expected = {
        f"{base}~{name}": transform(name, FIX[base].points) for base in DIHEDRAL_BASES for name in DIHEDRAL
    }
    actual = {f.case_id: f.points for f in load_custom("dihedral_variants.in")}
    assert actual == expected
    for points in actual.values():
        assert all(0 <= v <= 600 for p in points for v in p)


def test_random_exact_sets_are_reproducible():
    fixtures = load_custom("random_exact.in")
    assert [f.case_id for f in fixtures] == [f"mixed-n{n}-seed{seed}" for n, seed in RANDOM_EXACT_SPECS]
    for (n, seed), fixture in zip(RANDOM_EXACT_SPECS, fixtures):
        assert list(fixture.points) == mixed_points(Random(seed), n)
    # 混入重複點與共線點（原規格第 8.7 項）
    assert any(len(set(f.points)) < len(f.points) for f in fixtures)
    sizes = {len(f.points) for f in fixtures}
    assert {4, 5, 8, 16, 30, 50} <= sizes


def _has_collinear_triple(points):
    pts = sorted(set(points))
    return any(
        (q[0] - p[0]) * (r[1] - p[1]) == (q[1] - p[1]) * (r[0] - p[0])
        for i, p in enumerate(pts) for j, q in enumerate(pts[i + 1:], i + 1) for r in pts[j + 1:]
    )


def test_random_exact_sets_include_collinear_points():
    fixtures = load_custom("random_exact.in")
    assert sum(_has_collinear_triple(f.points) for f in fixtures) >= len(fixtures) // 2


def test_random_scipy_sets_are_reproducible_and_general():
    fixtures = load_custom("random_scipy.in")
    sizes = []
    for fixture in fixtures:
        n = int(fixture.case_id.split("-n")[1].split("-")[0])
        seed = int(fixture.case_id.split("seed")[1])
        assert list(fixture.points) == general_points(Random(seed), n)
        assert general_position_problem(list(fixture.points)) is None
        sizes.append(n)
    assert sorted(sizes) == [50, 50, 50, 200, 200]


def test_case_marker_convention():
    for name in custom_files():
        text = (CUSTOM / name).read_text(encoding="utf-8")
        assert text.startswith("# "), name
        assert CASE_MARK in text, name
        assert "\r" not in text, name
