# Copyright (c) 2026 NitanCos
# NSYSU Design and Analysis of Algorithms — Term Project: Voronoi Diagram (Divide-and-Conquer)

"""測試失敗訊息：一律附上可直接重現的點集、merge 位置與預期／實際差異。"""

from collections.abc import Iterable, Sequence

DETAIL_LIMIT = 40


def _number(v) -> str:
    return str(int(v)) if float(v).is_integer() else repr(v)


def format_points(points: Iterable[Sequence[float]]) -> str:
    return "[" + ", ".join(f"({_number(x)}, {_number(y)})" for x, y in points) + "]"


def failure(
    title: str,
    points: Iterable[Sequence[float]],
    details: Sequence[str],
    *,
    context: str | None = None,
) -> str:
    lines = [title, f"重現點集（原始輸入順序）：{format_points(points)}"]
    if context:
        lines.append(f"位置：{context}")
    shown = list(details[:DETAIL_LIMIT])
    lines.extend(f"  - {d}" for d in shown)
    if len(details) > DETAIL_LIMIT:
        lines.append(f"  … 另有 {len(details) - DETAIL_LIMIT} 項差異")
    return "\n".join(lines)


def merge_context(index: int, depth: int, left_ids: Sequence[int], right_ids: Sequence[int], points) -> str:
    """描述第幾次 merge、深度與左右子集合（全域 site index 及座標）。"""
    left = [tuple(points[i]) for i in left_ids]
    right = [tuple(points[i]) for i in right_ids]
    return (
        f"第 {index} 次 merge（0 起算），depth={depth}，"
        f"S_L index {tuple(left_ids)} = {format_points(left)}，"
        f"S_R index {tuple(right_ids)} = {format_points(right)}"
    )
