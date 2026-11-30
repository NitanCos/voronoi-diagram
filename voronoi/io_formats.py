# Copyright (c) 2026 NitanCos
# NSYSU Design and Analysis of Algorithms — Term Project: Voronoi Diagram (Divide-and-Conquer)

"""Binary 測資逐組讀取，以及 P/E 輸出文字格式；不呼叫建構演算法。"""

from collections.abc import Generator, Iterator
from dataclasses import dataclass
from pathlib import Path
from typing import BinaryIO

from voronoi.clip import IntSegment, output_segments
from voronoi.model import Point, VoronoiDiagram

STOP_MESSAGE = "讀入點數為零，檔案測試停止"
type IntPoint = tuple[int, int]


class FormatError(ValueError):
    """輸入／輸出文字檔的資料行格式錯誤。"""


@dataclass(frozen=True, slots=True)
class InputCase:
    """保留當組原始順序與重複點；不在 I/O 層去重。"""

    points: tuple[IntPoint, ...]

    @property
    def count(self) -> int:
        return len(self.points)


@dataclass(frozen=True, slots=True)
class InputStop:
    """明確區分 n=0 與普通 EOF，供 GUI 顯示規定訊息。"""

    message: str = STOP_MESSAGE


@dataclass(frozen=True, slots=True)
class OutputDocument:
    """可直接繪製的整數 P/E 記錄；讀入不重新計算 VD。"""

    points: tuple[IntPoint, ...]
    segments: tuple[IntSegment, ...]


def decode_input_line(raw: bytes) -> str:
    """UTF-8（含 BOM）→CP950→replacement；資料行 ASCII 不會損失。"""
    for encoding in ("utf-8-sig", "cp950"):
        try:
            return raw.decode(encoding)
        except UnicodeDecodeError:
            pass
    return raw.decode("utf-8", errors="replace")


def _integers(text: str, expected: int, line_number: int) -> tuple[int, ...]:
    tokens = text.split()
    if len(tokens) != expected:
        raise FormatError(f"第 {line_number} 行：預期 {expected} 個整數")
    try:
        return tuple(int(token) for token in tokens)
    except ValueError as error:
        raise FormatError(f"第 {line_number} 行：座標／點數必須為整數") from error


def parse_input(stream: BinaryIO) -> Iterator[InputCase | InputStop]:
    """每次 next 才消耗當組；yield case 後不預讀下一組。

    遇 0 yield 一次 InputStop，隨即結束；其後的 bytes 不解碼、不解析。
    stream 由呼叫端管理生命週期；可配合 GUI 的下一組按鈕。
    """
    def rows() -> Iterator[tuple[int, str]]:
        for number, raw in enumerate(stream, 1):
            text = decode_input_line(raw).strip()
            if text and not text.startswith("#"):
                yield number, text

    data = rows()
    for number, text in data:
        (count,) = _integers(text, 1, number)
        if count == 0:
            yield InputStop()
            return
        if count < 0:
            raise FormatError(f"第 {number} 行：點數不可為負")
        points: list[IntPoint] = []
        for _ in range(count):
            try:
                point_line, coordinate = next(data)
            except StopIteration as error:
                raise FormatError(f"第 {number} 行開始的測資尚缺座標") from error
            x, y = _integers(coordinate, 2, point_line)
            if not (0 <= x <= 600 and 0 <= y <= 600):
                raise FormatError(f"第 {point_line} 行：座標需在 [0,600]")
            points.append((x, y))
        yield InputCase(tuple(points))


def read_input(path: str | Path) -> Generator[InputCase | InputStop, None, None]:
    """檔案 iterator；提早停止時呼叫 close()，立即釋放檔案。"""
    with Path(path).open("rb") as stream:
        yield from parse_input(stream)


def _input_integer_point(point: Point) -> IntPoint:
    x, y = point
    if not (0 <= x <= 600 and 0 <= y <= 600 and x == int(x) and y == int(y)):
        raise ValueError("輸出的 P 必須是 [0,600] 的整數輸入點")
    return int(x), int(y)


def build_output(diagram: VoronoiDiagram) -> OutputDocument:
    """只轉接 VD 結果；不建構或修改 diagram。"""
    points = tuple(sorted({_input_integer_point(diagram.points[i]) for i in diagram.site_ids}))
    return OutputDocument(points, output_segments(diagram.edges, points=diagram.points))


def serialize_output(document: OutputDocument) -> str:
    """D-12：LF、無尾端空白、檔尾換行；P／E 各自正規化排序去重。"""
    points = sorted(set(document.points))
    segments = set()
    for x1, y1, x2, y2 in document.segments:
        a, b = sorted(((x1, y1), (x2, y2)))
        if a != b:
            segments.add((*a, *b))
    lines = [f"P {x} {y}" for x, y in points]
    lines.extend(f"E {x1} {y1} {x2} {y2}" for x1, y1, x2, y2 in sorted(segments))
    return "\n".join(lines) + "\n"


def write_output(path: str | Path, diagram: VoronoiDiagram) -> None:
    # 寫 bytes，不讓 Windows text mode 將 LF 轉為 CRLF。
    Path(path).write_bytes(serialize_output(build_output(diagram)).encode("utf-8"))


def parse_output(text: str) -> OutputDocument:
    """讀入 P/E 直接顯示；容忍 CRLF、空行與尾端空白，保持記錄順序。"""
    points: list[IntPoint] = []
    segments: list[IntSegment] = []
    for number, line in enumerate(text.splitlines(), 1):
        tokens = line.split()
        if not tokens or tokens[0].startswith("#"):
            continue
        if tokens[0] == "P":
            x, y = _integers(" ".join(tokens[1:]), 2, number)
            points.append((x, y))
        elif tokens[0] == "E":
            segments.append(_integers(" ".join(tokens[1:]), 4, number))
        else:
            raise FormatError(f"第 {number} 行：未知的 P/E 記錄")
    return OutputDocument(tuple(points), tuple(segments))


def read_output(path: str | Path) -> OutputDocument:
    return parse_output(Path(path).read_bytes().decode("utf-8-sig"))
