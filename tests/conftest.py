# Copyright (c) 2026 NitanCos
# NSYSU Design and Analysis of Algorithms — Term Project: Voronoi Diagram (Divide-and-Conquer)

"""手工菱形 VD，完全不依賴 bisector helper 或建構演算法。"""

from math import hypot, inf

import pytest

from voronoi.model import Edge, VoronoiDiagram


@pytest.fixture
def diamond_diagram():
    points = ((103.0, 200.0), (193.0, 64.0), (193.0, 370.0), (283.0, 200.0))
    upper_y, lower_y = 22002 / 136, 44400 / 170
    upper_length, lower_length = hypot(136, 90), hypot(170, 90)
    upper_t, lower_t = 45 * upper_length / 136, -45 * lower_length / 170
    edges = (
        Edge(0, 1, (148.0, 132.0), (136 / upper_length, 90 / upper_length), -inf, upper_t),
        Edge(0, 2, (148.0, 285.0), (-170 / lower_length, 90 / lower_length), lower_t, inf),
        Edge(0, 3, (193.0, 200.0), (0.0, 1.0), upper_y - 200, lower_y - 200),
        Edge(1, 3, (238.0, 132.0), (-136 / upper_length, 90 / upper_length), -inf, upper_t),
        Edge(2, 3, (238.0, 285.0), (170 / lower_length, 90 / lower_length), lower_t, inf),
    )
    return VoronoiDiagram(points, (0, 1, 2, 3), edges, (0, 1, 3, 2))


def pytest_addoption(parser):
    parser.addoption(
        "--reference-engine",
        action="store_true",
        default=False,
        help="以 tests/support/reference_engine（暴力參考解的測試替身）取代 baseline engine，"
        "驗證 tests/phase1b 對正確 engine 不會誤判；不是演算法驗收。",
    )
    parser.addoption(
        "--run-slow",
        action="store_true",
        default=False,
        help="執行標記為 slow 的測試（例如 D-02 laziness 計時，n≈1500）；預設 skip。",
    )


def pytest_configure(config):
    config.addinivalue_line("markers", "slow: 耗時的測試，需 --run-slow 才執行")


def pytest_collection_modifyitems(config, items):
    if config.getoption("--run-slow"):
        return
    skip = pytest.mark.skip(reason="slow 測試預設 skip；以 --run-slow 執行")
    for item in items:
        if "slow" in item.keywords:
            item.add_marker(skip)
