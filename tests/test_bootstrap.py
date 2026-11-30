# Copyright (c) 2026 NitanCos
# NSYSU Design and Analysis of Algorithms — Term Project: Voronoi Diagram (Divide-and-Conquer)

"""離線 bootstrap 檢查；官方檔 hash 只驗證下載完整性，不是 I/O parser 驗收。"""

from hashlib import sha256
from pathlib import Path

import pytest


ROOT = Path(__file__).resolve().parents[1]


@pytest.mark.parametrize(
    ("filename", "digest"),
    [
        ("sample_a.txt", "816dbb1caaefbfe7d746c5cdf04b294733c2da0dae80fe459c2e42ecc43d5ef0"),
        ("sample_b.txt", "cb6728b1dfcd3fd56dcca0049a02eac73e2ddc8988b0a096c98f5996cefbaaae"),
        ("vd_testdata.in", "ee35adcae68eb624244dfd429110a59212c0edd19517cbea358e2ed1146bf27d"),
        ("vd_testdata_pure.in", "5b66c78f6bb5aac1a48af8c46e5f0d70acad9bec649d5e5e22c63da30a352983"),
    ],
)
def test_official_download_bytes(filename, digest):
    assert sha256((ROOT / "data" / "official" / filename).read_bytes()).hexdigest() == digest


def test_python_sources_have_required_utf8_copyright():
    header = (
        "# Copyright (c) 2026 NitanCos\n"
        "# NSYSU Design and Analysis of Algorithms — Term Project: Voronoi Diagram (Divide-and-Conquer)\n"
    )
    sources = [*ROOT.joinpath("voronoi").rglob("*.py"), *ROOT.joinpath("tests").rglob("*.py")]
    assert sources
    for source in sources:
        assert source.read_text(encoding="utf-8").startswith(header), source


def test_tkinter_import_and_headless_tcl():
    import tkinter

    # Tcl 不需要顯示伺服器；不建立 Tk root，不宣稱視窗可用。
    interpreter = tkinter.Tcl()
    assert interpreter.eval("expr {6 * 7}") == "42"


def test_test_only_dependencies_import():
    import numpy
    import scipy.spatial

    # 僅確認測試 oracle 可載入，不在 Phase 0 呼叫 Voronoi。
    assert numpy.__version__
    assert callable(scipy.spatial.Voronoi)
