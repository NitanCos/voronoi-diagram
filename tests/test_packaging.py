# Copyright (c) 2026 NitanCos
# NSYSU Design and Analysis of Algorithms — Term Project: Voronoi Diagram (Divide-and-Conquer)

"""Phase 3A 打包：`main.py --selftest`（不打包，直接呼叫進入函式）、原始碼合併檔、run.bat 與 spec 設定。

打包後的 exe 由 packaging\\build.bat 第 3 步與 Windows Sandbox 另外驗證（見 docs/CODEX_PROGRESS.md）。
"""

import ast
import importlib.util
import re
import shutil
from pathlib import Path

import pytest

import main
from tests.gui.tk_support import create_root

ROOT = Path(__file__).resolve().parents[1]
OFFICIAL = ROOT / "data" / "official"
PROBE = "voronoi/engines/_dcel_probe.py"


def _load_make_delivery():
    spec = importlib.util.spec_from_file_location("make_delivery", ROOT / "packaging" / "make_delivery.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


delivery = _load_make_delivery()


def _testdata(tmp_path: Path) -> Path:
    folder = tmp_path / "testdata"
    folder.mkdir()
    for name in delivery.OFFICIAL_FILES:
        shutil.copyfile(OFFICIAL / name, folder / name)
    return folder


def _lines(path: Path) -> list[str]:
    return path.read_text(encoding="utf-8").splitlines()


# ---------------------------------------------------------------- --selftest


def test_selftest_passes_in_development_environment(tmp_path):
    import tkinter

    create_root(tkinter).destroy()  # 沒有顯示環境時 skip（例如 WSL 未設定 DISPLAY）
    output = tmp_path / "結果 資料夾" / "selftest.txt"
    assert main.selftest(output, _testdata(tmp_path)) is True
    lines = _lines(output)
    assert lines[-1] == "SELFTEST PASS"
    assert not any("FAIL" in line for line in lines[:-1])
    for step in ("[1] 環境", "[2] 官方測資", "[3] 官方 sample", "[4] 建立 VoronoiApp 視窗"):
        assert any(line.startswith(step) for line in lines), step
    assert sum("dcel == baseline：True" in line for line in lines) == 2 * main.OFFICIAL_GROUPS
    assert sum("相同：True" in line for line in lines) == len(main.OFFICIAL_SAMPLES)
    assert any(line.startswith("  畫布 cget：(600, 600)，winfo：(600, 600)") for line in lines)
    started = float(next(line for line in lines if line.startswith("started_epoch=")).split("=")[1])
    ready = float(next(line for line in lines if line.startswith("window_ready_epoch=")).split("=")[1])
    assert started <= ready


def test_selftest_reports_missing_testdata(tmp_path, monkeypatch):
    monkeypatch.setattr(main, "find_testdata", lambda base=None: None)
    monkeypatch.setattr(main, "_step_window", lambda report: report.line("[4] （測試中略過）"))
    output = tmp_path / "selftest.txt"
    assert main.selftest(output) is False
    assert _lines(output)[-1] == "SELFTEST FAIL: testdata missing"


def test_selftest_records_exceptions_and_continues(tmp_path, monkeypatch):
    def broken(report, testdata):
        raise RuntimeError("故意的錯誤")

    monkeypatch.setattr(main, "_step_official_samples", broken)
    monkeypatch.setattr(main, "_step_window", lambda report: report.line("[4] （測試中略過）"))
    output = tmp_path / "selftest.txt"
    assert main.selftest(output, _testdata(tmp_path)) is False
    text = output.read_text(encoding="utf-8")
    assert "Traceback (most recent call last)" in text and "RuntimeError: 故意的錯誤" in text
    assert "[4] （測試中略過）" in text  # 例外之後的步驟仍執行
    assert text.splitlines()[-1] == "SELFTEST FAIL: 官方 sample：RuntimeError: 故意的錯誤"


def test_selftest_detects_wrong_group_count(tmp_path, monkeypatch):
    monkeypatch.setattr(main, "_step_window", lambda report: report.line("[4] （測試中略過）"))
    folder = _testdata(tmp_path)
    (folder / "vd_testdata_pure.in").write_bytes(b"2\n1 1\n2 2\n0\n")
    assert main.selftest(tmp_path / "selftest.txt", folder) is False
    assert _lines(tmp_path / "selftest.txt")[-1] == "SELFTEST FAIL: vd_testdata_pure.in 讀到 1 組，預期 20 組"


def test_find_testdata_next_to_or_above_executable(tmp_path):
    app = tmp_path / "bin" / "VoronoiDiagram"  # onedir（P3-D6）：exe 在 bin\VoronoiDiagram\，testdata 在上兩層
    app.mkdir(parents=True)
    (tmp_path / "src").mkdir()
    assert main.find_testdata(app) is None
    folder = _testdata(tmp_path)
    assert main.find_testdata(app) == folder
    assert main.find_testdata(tmp_path / "bin") == folder
    assert main.find_testdata(tmp_path / "src") == folder
    assert main.find_testdata(tmp_path) == folder
    assert main.find_testdata(app / "_internal") is None  # 只往上找兩層


def test_run_without_arguments_opens_gui_only(monkeypatch):
    calls = []
    monkeypatch.setattr(main, "main", lambda: calls.append("gui"))
    monkeypatch.setattr(main, "selftest", lambda *args: calls.append(("selftest", args)) or True)
    assert main.run([]) == 0
    assert calls == ["gui"]
    assert main.run(["--selftest", "out.txt"]) == 0
    assert calls == ["gui", ("selftest", ("out.txt",))]


def test_main_module_keeps_gui_entry_point():
    from gui import app

    assert main.main is app.main
    source = (ROOT / "main.py").read_text(encoding="utf-8")
    assert 'if __name__ == "__main__":\n    sys.exit(run(sys.argv[1:]))\n' in source


def test_dpi_awareness_reports_unaware_for_this_process():
    text = main.dpi_awareness()
    assert main._dpi_unaware(text), text


# ---------------------------------------------------------------- 原始碼合併檔


def _runtime_files() -> set[str]:
    files = {path.relative_to(ROOT).as_posix() for package in ("voronoi", "gui")
             for path in (ROOT / package).rglob("*.py") if "__pycache__" not in path.parts}
    return (files | {"main.py"}) - {PROBE}


def _sections(data: bytes) -> list[tuple[str, bytes]]:
    pattern = re.compile(rb"^# ===== BEGIN FILE: (.+?) =====\n(.*?)^# ===== END FILE: \1 =====\n", re.S | re.M)
    return [(match.group(1).decode("utf-8"), match.group(2)) for match in pattern.finditer(data)]


def test_combined_source_first_line_and_header():
    data = delivery.combined_source()
    text = data.decode("utf-8")
    assert data.startswith(b"# $LAN=PYTHON$\n")
    header = text.split("# ===== BEGIN FILE:")[0]
    for phrase in ("VoronoiDiagram", "不可直接執行", "run.bat", "src\\README.md",
                   "測試用探針", "完整原始碼見 src\\"):
        assert phrase in header


def test_combined_source_contains_every_runtime_file_byte_for_byte():
    sections = _sections(delivery.combined_source())
    names = [name for name, _ in sections]
    assert len(names) == len(set(names))
    assert set(names) == _runtime_files()
    assert names == delivery.runtime_sources()
    assert names[-1] == "main.py"
    for name, content in sections:
        assert content == (ROOT / name).read_bytes(), name


def test_combined_source_excludes_tests_and_probe():
    data = delivery.combined_source()
    names = [name for name, _ in _sections(data)]
    assert not any(name.startswith("tests/") for name in names)
    assert PROBE not in names
    assert b"BEGIN FILE: tests/" not in data and b"BEGIN FILE: " + PROBE.encode() not in data


# ---------------------------------------------------------------- 交付資料夾與建置設定


def test_run_bat_uses_only_relative_paths():
    text = delivery.RUN_BAT
    text.encode("ascii")
    assert 'start "" "%~dp0bin\\VoronoiDiagram\\VoronoiDiagram.exe"' in text  # onedir（P3-D6）
    assert not re.search(r"[A-Za-z]:\\", text)
    assert "runas" not in text.lower()


def test_delivery_readme_starts_with_smartscreen_note():
    text = (ROOT / "packaging" / "delivery_README.txt").read_text(encoding="utf-8")
    note = text.index("Windows 已保護您的電腦")
    assert note < text.index("1. 執行方式")
    assert "其他資訊" in text[note:text.index("1. 執行方式")] and "仍要執行" in text[note:text.index("1. 執行方式")]
    assert "數位簽章" in text[note:text.index("1. 執行方式")]


def test_spec_is_onedir_windowed_and_excludes_dev_dependencies():
    spec = (ROOT / "packaging" / "VoronoiDiagram.spec").read_text(encoding="utf-8")
    tree = ast.parse(spec)
    excludes = next(node.value for node in ast.walk(tree)
                    if isinstance(node, ast.Assign) and getattr(node.targets[0], "id", None) == "EXCLUDES")
    names = set(ast.literal_eval(excludes))
    assert {"numpy", "scipy", "matplotlib", "pytest", "_pytest", "PyInstaller", "tests", "bench",
            "voronoi.engines._dcel_probe"} <= names
    assert "console=False" in spec and 'name="VoronoiDiagram"' in spec and "upx=False" in spec
    # onedir（P3-D6）：EXE 不含 binaries，由 COLLECT 放到同一資料夾
    assert "exclude_binaries=True" in spec and "COLLECT(" in spec
    assert spec.count("upx=False") == 2  # EXE 與 COLLECT 都不壓縮


def test_custom_cases_follow_case_markers():
    path = ROOT / "data" / "custom" / "amendments.in"
    cases = list(delivery._cases(path))
    markers = sum(line.startswith("# case:") for line in path.read_text(encoding="utf-8").splitlines())
    assert [index for index, _, _ in cases] == list(range(1, markers + 1))
    assert cases[0][1] == "a01-two-points-reversed-input" and cases[0][2] == [(400, 300), (200, 300)]


def _imports(path: Path) -> set[str]:
    names = set()
    for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
        if isinstance(node, ast.Import):
            names |= {alias.name.split(".")[0] for alias in node.names}
        elif isinstance(node, ast.ImportFrom) and node.module and node.level == 0:
            names.add(node.module.split(".")[0])
    return names


def test_runtime_does_not_import_pyinstaller():
    offenders = [name for name in sorted(_runtime_files() | {PROBE}) if "PyInstaller" in _imports(ROOT / name)]
    assert not offenders


# ---------------------------------------------------------------- Windows Sandbox 設定


def _load_sandbox():
    spec = importlib.util.spec_from_file_location("sandbox_selftest", ROOT / "packaging" / "sandbox_selftest.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_wsb_template_has_no_host_paths_and_disables_networking():
    text = (ROOT / "packaging" / "sandbox_selftest.wsb.template").read_text(encoding="utf-8")
    body = text[text.index("<Configuration>"):]
    assert not re.search(r"<HostFolder>[A-Za-z]:\\", body)
    assert {"{delivery}", "{inputs}", "{result}", "{networking}"} <= set(re.findall(r"\{[a-z]+\}", body))


def test_rendered_wsb_maps_delivery_read_only_and_result_writable(tmp_path):
    import xml.etree.ElementTree as ET

    sandbox = _load_sandbox()
    template = (ROOT / "packaging" / "sandbox_selftest.wsb.template").read_text(encoding="utf-8")
    paths = {key: tmp_path / name for key, name in
             (("delivery", "交付 & 資料夾"), ("inputs", "inputs"), ("result", "result"))}
    root = ET.fromstring(sandbox.render_wsb(template, **paths))
    assert root.findtext("Networking") == "Disable"
    mapped = {Path(folder.findtext("HostFolder")): folder.findtext("ReadOnly") for folder in root.iter("MappedFolder")}
    assert mapped == {paths["delivery"]: "true", paths["inputs"]: "true", paths["result"]: "false"}
    assert "sandbox_logon.ps1" in root.findtext("LogonCommand/Command")
    with pytest.raises(ValueError):
        sandbox.render_wsb(template, delivery=Path("relative"), inputs=paths["inputs"], result=paths["result"])
    with pytest.raises(ValueError):
        sandbox.render_wsb(template, networking="Default", **paths)


def test_sandbox_logon_script_is_ascii_and_runs_selftest_and_marks_zip():
    text = (ROOT / "packaging" / "sandbox_logon.ps1").read_bytes().decode("ascii")
    assert "--selftest" in text and "Zone.Identifier" in text and "ZoneId=3" in text
    assert r"VoronoiDiagram\bin\VoronoiDiagram\VoronoiDiagram.exe" in text  # onedir（P3-D6）
    assert "Shell.Application" in text and "selftest_download.txt" in text  # 模擬下載後以檔案總管的 zip 處理器解壓縮
    assert text.rstrip().endswith("Log 'done'")


def test_sandbox_result_read_tolerates_file_locked_by_sandbox(tmp_path, monkeypatch):
    sandbox = _load_sandbox()
    path = tmp_path / "logon.txt"
    path.write_text("done\n", encoding="utf-8")
    assert sandbox._read(path) == "done\n"

    def locked(*args, **kwargs):
        raise PermissionError(13, "Permission denied")

    monkeypatch.setattr(Path, "read_text", locked)
    assert sandbox._read(path) == ""  # sandbox 正在寫入時視為尚未完成，不中止等待


def test_sandbox_startup_times_from_launch_and_selftest_marks():
    sandbox = _load_sandbox()
    text = "started_epoch=100.500\nwindow_ready_epoch=101.250\n"
    assert sandbox.startup_times("99000", text) == pytest.approx((1.5, 2.25))
    assert sandbox.startup_times(None, text) == (None, None)
    assert sandbox.startup_times("99000", "started_epoch=100.5\n") == (pytest.approx(1.5), None)


# ---------------------------------------------------------------- 建置輸出在 repo 外（F-P1）


def test_default_output_dir_is_outside_repo_and_overridable(tmp_path, monkeypatch):
    monkeypatch.delenv(delivery.OUTPUT_ENV, raising=False)
    default = delivery.default_output_dir()
    assert default == ROOT.parent / "Voronoi-Algorithm-dist"
    assert ROOT not in default.parents and default != ROOT
    monkeypatch.setenv(delivery.OUTPUT_ENV, str(tmp_path / "自訂 輸出"))
    assert delivery.default_output_dir() == (tmp_path / "自訂 輸出").resolve()


def test_build_bat_writes_everything_to_the_external_output_dir():
    text = (ROOT / "packaging" / "build.bat").read_text(encoding="utf-8")
    assert r'set "OUT=%%~fI\Voronoi-Algorithm-dist"' in text and 'set "VORONOI_DIST_DIR=%OUT%"' in text
    assert r'--distpath "%OUT%\pyinstaller" --workpath "%OUT%\build"' in text
    assert r'"%OUT%\VoronoiDiagram\bin\VoronoiDiagram\VoronoiDiagram.exe" --selftest' in text  # onedir（P3-D6）
    # 不再寫入 repo 內的 dist\ 或 build\（只允許 %OUT% 之下）
    assert not re.search(r"(?<![%\w])(dist|build)[\\]", text.replace("%OUT%\\build", ""))


def test_spec_rejects_binaries_from_outside_the_build_environment():
    spec = (ROOT / "packaging" / "VoronoiDiagram.spec").read_text(encoding="utf-8")
    assert 'os.path.join(sys.base_prefix, "Library", "bin")' in spec  # 建置環境的 DLL 資料夾放在 PATH 最前面
    assert "for name, source, _ in a.binaries" in spec and "raise SystemExit" in spec
    assert spec.index("raise SystemExit") < spec.index("pyz = PYZ(")


# ---------------------------------------------------------------- 交付的 src\ 不含 zip


def test_delivery_source_without_git_also_excludes_submission(monkeypatch):
    def no_git(*args, **kwargs):
        raise OSError("git 不可用")

    monkeypatch.setattr(delivery.subprocess, "run", no_git)
    names, commit, dirty = delivery.tracked_files()
    assert commit is None and dirty == []
    assert names and not [name for name in names if name.startswith("submission/") or name.lower().endswith(".zip")]
