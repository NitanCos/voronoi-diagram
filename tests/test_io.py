# Copyright (c) 2026 NitanCos
# NSYSU Design and Analysis of Algorithms — Term Project: Voronoi Diagram (Divide-and-Conquer)

from io import BytesIO
from pathlib import Path
from random import Random

import pytest

from voronoi.io_formats import (
    STOP_MESSAGE, FormatError, InputCase, InputStop, OutputDocument, build_output,
    decode_input_line, parse_input, parse_output, read_input, read_output,
    serialize_output, write_output,
)
from voronoi.model import VoronoiDiagram

OFFICIAL = Path(__file__).resolve().parents[1] / "data" / "official"


def test_both_official_inputs_match_and_stop_before_interference():
    annotated = list(read_input(OFFICIAL / "vd_testdata.in"))
    pure = list(read_input(OFFICIAL / "vd_testdata_pure.in"))
    assert annotated == pure
    assert len(annotated) == 21
    assert isinstance(annotated[-1], InputStop)
    assert annotated[-1].message == STOP_MESSAGE
    assert [case.count for case in annotated[:-1]] == [2, 2, 3, 3, 3, 3, 3, 3, 3, 4, 4, 4, 4, 4, 5, 5, 5, 6, 12, 15]
    assert annotated[1].points == ((200, 200), (200, 200))
    assert annotated[10].points == ((193, 64), (193, 370), (103, 200), (283, 200))


@pytest.mark.parametrize("encoding", ["utf-8", "utf-8-sig", "cp950"])
def test_input_encodings_comments_empty_lines_and_zero(encoding):
    content = "# 中文註解\r\n\r\n  # 忽略\r\n2\r\n0 600\r\n600 0\r\n0\r\n不是資料\r\n"
    cases = list(parse_input(BytesIO(content.encode(encoding))))
    assert cases == [InputCase(((0, 600), (600, 0))), InputStop()]


def test_bad_comment_bytes_are_tolerated():
    assert "�" in decode_input_line(b"#\xff\xff")
    assert list(parse_input(BytesIO(b"#\xff\xff\n1\n3 4\n0\n"))) == [InputCase(((3, 4),)), InputStop()]


def test_each_next_only_consumes_current_case_and_zero_never_reads_tail():
    class Guarded(BytesIO):
        def __next__(self):
            if self.tell() >= len(b"1\n1 2\n0\n"):
                raise AssertionError("不應讀取 0 後的資料")
            return super().__next__()

    stream = Guarded(b"1\n1 2\n0\n\xff invalid\n")
    iterator = parse_input(stream)
    assert stream.tell() == 0
    assert next(iterator) == InputCase(((1, 2),))
    assert stream.tell() == len(b"1\n1 2\n")
    assert next(iterator) == InputStop()
    assert list(iterator) == []
    assert stream.tell() == len(b"1\n1 2\n0\n")


def test_eof_without_zero_and_empty_file():
    assert list(parse_input(BytesIO(b""))) == []
    assert list(parse_input(BytesIO(b"1\n1 2"))) == [InputCase(((1, 2),))]


@pytest.mark.parametrize("data", [b"-1\n", b"2\n1 2\n", b"x\n", b"1\n601 2\n", b"1\n1 x\n", b"1 2\n"])
def test_malformed_input_is_explicit(data):
    with pytest.raises(FormatError, match="第"):
        list(parse_input(BytesIO(data)))


def test_manual_diamond_pipeline_matches_sample_a_tokens(diamond_diagram, tmp_path):
    destination = tmp_path / "diamond.txt"
    original_edges = diamond_diagram.edges
    write_output(destination, diamond_diagram)
    raw = destination.read_bytes()
    expected = (OFFICIAL / "sample_a.txt").read_bytes()
    assert [line.split() for line in raw.splitlines()] == [line.split() for line in expected.splitlines()]
    assert b"\r" not in raw
    assert raw.endswith(b"\n")
    assert all(not line.endswith((b" ", b"\t")) for line in raw.splitlines())
    assert read_output(destination) == build_output(diamond_diagram)
    assert diamond_diagram.edges is original_edges


def test_official_output_loads_without_any_engine(tmp_path):
    sample_a = read_output(OFFICIAL / "sample_a.txt")
    sample_b = read_output(OFFICIAL / "sample_b.txt")
    assert len(sample_a.points) == 4 and len(sample_a.segments) == 5
    assert len(sample_b.points) == 121 and len(sample_b.segments) == 20
    assert sample_a.segments[0] == (0, 34, 193, 161)
    text = "P 1 2  \r\nE 3 4 5 6 \r\n"
    assert parse_output(text) == OutputDocument(((1, 2),), ((3, 4, 5, 6),))
    path = tmp_path / "bom.txt"
    path.write_bytes(text.encode("utf-8-sig"))
    assert read_output(path) == parse_output(text)


def test_p_deduplication_and_sorting_and_empty_output():
    points = ((400.0, 200.0), (100.0, 200.0), (100.0, 200.0))
    diagram = VoronoiDiagram(points, (0, 1, 2), (), ())
    assert build_output(diagram).points == ((100, 200), (400, 200))
    assert serialize_output(build_output(diagram)) == "P 100 200\nP 400 200\n"
    assert serialize_output(OutputDocument((), ())) == "\n"
    assert parse_output("\n") == OutputDocument((), ())
    with pytest.raises(ValueError):
        build_output(VoronoiDiagram(((1.5, 2.0),), (0,), (), ()))


@pytest.mark.parametrize("text", ["Q 1 2", "P 1", "E 1 2 3", "P a b"])
def test_invalid_output_records(text):
    with pytest.raises(FormatError):
        parse_output(text)


def test_seeded_output_roundtrip_normalization_and_order_independence():
    rng = Random(153040064)
    for _ in range(100):
        points = tuple((rng.randrange(601), rng.randrange(601)) for _ in range(10))
        segments = tuple(tuple(rng.randrange(601) for _ in range(4)) for _ in range(20))
        document = OutputDocument(points + points[:2], segments + segments[:2])
        text = serialize_output(document)
        decoded = parse_output(text)
        assert decoded.points == tuple(sorted(set(points)))
        expected = set()
        for x1, y1, x2, y2 in segments:
            a, b = sorted(((x1, y1), (x2, y2)))
            if a != b:
                expected.add((*a, *b))
        assert decoded.segments == tuple(sorted(expected))
        assert serialize_output(decoded) == text  # 正規化冪等。
        assert serialize_output(OutputDocument(document.points[::-1], document.segments[::-1])) == text
        assert parse_output(text.replace("\n", "  \r\n")) == decoded
