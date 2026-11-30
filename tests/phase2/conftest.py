# Copyright (c) 2026 NitanCos
# NSYSU Design and Analysis of Algorithms — Term Project: Voronoi Diagram (Divide-and-Conquer)

"""Phase 2 fixture：dcel 以 pytest.importorskip 載入，不存在時相關測試 skip；baseline 為參照實作。"""

import pytest


@pytest.fixture(scope="session")
def dcel():
    return pytest.importorskip("voronoi.engines.dcel")


@pytest.fixture(scope="session")
def baseline():
    from voronoi.engines import baseline as module

    return module
