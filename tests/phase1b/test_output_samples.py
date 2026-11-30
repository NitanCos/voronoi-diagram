# Copyright (c) 2026 NitanCos
# NSYSU Design and Analysis of Algorithms — Term Project: Voronoi Diagram (Divide-and-Conquer)

"""輸出層驗收（原規格第 8.2、8.3 項；AMENDMENTS A-04）：由真正的 construct() 產生後 token 比對。

幾何 soundness 在 raw edge 上另外檢查（test_reference_fixtures.py）；這裡只驗輸出政策
（D-11 合併、截斷、floor、排序、去重）與 D-12 文字格式，兩者分開。
"""

from pathlib import Path

import pytest

from tests.support.fixtures import OFFICIAL, custom_by_id, sample_b_points
from tests.support.report import failure
from voronoi.io_formats import build_output, read_output, serialize_output, write_output

FIX = custom_by_id()


def _tokens(text: str):
    return [line.split() for line in text.replace("\r\n", "\n").splitlines() if line.strip()]


def _diff(expected, actual):
    lines = []
    for i in range(max(len(expected), len(actual))):
        e = expected[i] if i < len(expected) else None
        a = actual[i] if i < len(actual) else None
        if e != a:
            lines.append(f"第 {i + 1} 行：預期 {e}，實際 {a}")
    return lines


@pytest.mark.parametrize(
    "points, sample",
    [
        pytest.param(FIX["diamond"].points, "sample_a.txt", id="sample_a"),
        pytest.param(sample_b_points(), "sample_b.txt", id="sample_b"),
    ],
)
def test_constructed_output_matches_official_sample_tokens(engine, points, sample, tmp_path):
    result = engine.construct(list(points))
    text = serialize_output(build_output(result.diagram))
    expected = _tokens((OFFICIAL / sample).read_text(encoding="utf-8"))
    actual = _tokens(text)
    assert actual == expected, failure(f"{sample}：construct 後的輸出與官方 token 不同", points, _diff(expected, actual))
    path = Path(tmp_path) / "out.txt"
    write_output(path, result.diagram)
    raw = path.read_bytes()
    assert b"\r" not in raw and raw.endswith(b"\n") and b" \n" not in raw
    assert read_output(path) == build_output(result.diagram)


@pytest.mark.parametrize(
    "name, lines",
    [
        (
            "square",
            ["P 100 100", "P 100 200", "P 200 100", "P 200 200", "E 0 150 600 150", "E 150 0 150 600"],
        ),
        (
            "a03-integer-vertex-floor",
            ["P 200 200", "P 200 300", "P 300 200", "P 300 300", "E 0 250 600 250", "E 250 0 250 600"],
        ),
        ("official-two-horizontal", ["P 200 200", "P 400 200", "E 300 0 300 600"]),
        ("official-two-vertical", ["P 200 200", "P 200 400", "E 0 300 600 300"]),
        ("official-single", ["P 300 300"]),
    ],
)
def test_integer_vertices_and_merged_lines_in_output(engine, name, lines):
    """由實際求交得到的整數 vertex，floor 後不可少 1；共線相接的 ray 依 D-11 合併成長線。"""
    points = FIX[name].points
    text = serialize_output(build_output(engine.construct(list(points)).diagram))
    expected = [line.split() for line in lines]
    actual = _tokens(text)
    assert actual == expected, failure(f"{name}：輸出 token", points, _diff(expected, actual))


def test_empty_input_output_is_single_newline(engine):
    assert serialize_output(build_output(engine.construct([]).diagram)) == "\n"
