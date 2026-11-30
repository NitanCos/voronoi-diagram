# Copyright (c) 2026 NitanCos
# NSYSU Design and Analysis of Algorithms — Term Project: Voronoi Diagram (Divide-and-Conquer)

"""engine fixture：參數化為 baseline 與 dcel（P2-D2），各以 pytest.importorskip 載入，不存在時該組 skip。

`--reference-engine` 只用於驗證測試本身（見 tests/support/reference_engine.py）：
只替換 baseline 那一組，dcel 那一組 skip。
"""

import pytest


@pytest.fixture(scope="session", params=["baseline", "dcel"])
def engine(request):
    if request.config.getoption("--reference-engine"):
        if request.param == "dcel":
            pytest.skip("--reference-engine 只替換 baseline，驗證測試本身；dcel 這一組不執行")
        from tests.support import reference_engine

        return reference_engine
    return pytest.importorskip(f"voronoi.engines.{request.param}")
