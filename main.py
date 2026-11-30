# Copyright (c) 2026 NitanCos
# NSYSU Design and Analysis of Algorithms — Term Project: Voronoi Diagram (Divide-and-Conquer)

"""程式進入點：在 repo 根目錄執行 `python main.py` 開啟 GUI。

選用參數 `--selftest <輸出路徑>`（Phase 3A）：供乾淨環境自動檢查，不開互動 GUI。結果逐步寫入 UTF-8 純文字檔，
最後一行為 `SELFTEST PASS` 或 `SELFTEST FAIL: <原因>`。不帶參數時行為不變，直接開啟 GUI。
測資讀取 exe（或本檔）所在資料夾、上一層或上兩層的 `testdata\\`，不打包進 exe。
"""

import sys

from gui.app import main

SELFTEST_FLAG = "--selftest"
OFFICIAL_INPUTS = ("vd_testdata.in", "vd_testdata_pure.in")
OFFICIAL_GROUPS = 20  # data/official/README.md：兩份 .in 的有效測資各 20 組
OFFICIAL_SAMPLES = ("sample_a.txt", "sample_b.txt")
TK_ATTEMPTS = 3
DPI_NAMES = {0: "unaware", 1: "system aware", 2: "per-monitor aware"}


class _Report:
    """逐行寫入並 flush；記錄第一個失敗原因作為最後一行。"""

    def __init__(self, stream) -> None:
        self.stream = stream
        self.failure: str | None = None

    def line(self, text: str = "") -> None:
        self.stream.write(text + "\n")
        self.stream.flush()

    def fail(self, reason: str) -> None:
        self.line(f"  FAIL: {reason}")
        if self.failure is None:
            self.failure = reason


def _base_dir():
    from pathlib import Path

    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parent


def find_testdata(base=None):
    """依序找 `<base>`、上一層、上兩層的 `testdata\\`；找不到回傳 None。

    交付資料夾中 exe 在 `bin\\VoronoiDiagram\\`（onedir，P3-D6），testdata 在上兩層；`src\\main.py` 在上一層。
    """
    base = _base_dir() if base is None else base
    for candidate in (base / "testdata", base.parent / "testdata", base.parent.parent / "testdata"):
        if (candidate / OFFICIAL_INPUTS[0]).is_file():
            return candidate
    return None


def dpi_awareness() -> str:
    """以 ctypes 讀取程序與執行緒的 DPI awareness；回傳說明文字，unaware 時以 `process=0` 開頭。"""
    if sys.platform != "win32":
        return "不適用（非 Windows）"
    import ctypes

    parts = []
    value = ctypes.c_int(-1)
    try:
        result = ctypes.windll.shcore.GetProcessDpiAwareness(None, ctypes.byref(value))
        parts.append(f"process={value.value}（{DPI_NAMES.get(value.value, '未知')}，HRESULT {result}）")
    except (AttributeError, OSError) as error:
        parts.append(f"process=?（GetProcessDpiAwareness 失敗：{error}）")
    try:
        user32 = ctypes.windll.user32
        user32.GetThreadDpiAwarenessContext.restype = ctypes.c_void_p
        user32.GetAwarenessFromDpiAwarenessContext.argtypes = [ctypes.c_void_p]
        context = user32.GetThreadDpiAwarenessContext()
        thread = user32.GetAwarenessFromDpiAwarenessContext(context)
        parts.append(f"thread={thread}（{DPI_NAMES.get(thread, '未知')}）")
    except (AttributeError, OSError) as error:
        parts.append(f"thread=?（{error}）")
    return "，".join(parts)


def _dpi_unaware(text: str) -> bool:
    return sys.platform != "win32" or text.startswith("process=0")


def _run_engine(engine, points):
    events, generator = [], engine.iter_construct(points)
    while True:
        try:
            events.append(next(generator))
        except StopIteration as stop:
            return events, stop.value


def _tokens(text: str):
    return [line.split() for line in text.replace("\r\n", "\n").splitlines() if line.strip()]


def _step_environment(report: _Report) -> None:
    import platform
    import time
    import tkinter

    report.line("[1] 環境")
    report.line(f"  Python：{sys.version.splitlines()[0]}")
    report.line(f"  Tk／Tcl：{tkinter.TkVersion}／{tkinter.TclVersion}")
    report.line(f"  sys.frozen：{getattr(sys, 'frozen', False)}")
    report.line(f"  執行檔：{sys.executable}")
    report.line(f"  平台：{platform.platform()}")
    if sys.platform == "win32":
        version = sys.getwindowsversion()
        report.line(f"  Windows：{version.major}.{version.minor}.{version.build}（{platform.win32_edition()}）")
    report.line(f"  時間：{time.strftime('%Y-%m-%d %H:%M:%S')}")
    dpi = dpi_awareness()
    report.line(f"  DPI awareness（Tk 建立前）：{dpi}")
    if not _dpi_unaware(dpi):
        report.fail(f"DPI awareness 不是 unaware：{dpi}")


def _step_official_inputs(report: _Report, testdata) -> None:
    import hashlib

    from voronoi.engines import baseline, dcel
    from voronoi.io_formats import InputStop, build_output, read_input, serialize_output

    report.line("[2] 官方測資：dcel 與 baseline 逐組比對")
    for name in OFFICIAL_INPUTS:
        path = testdata / name
        if not path.is_file():
            report.fail(f"testdata missing: {name}")
            continue
        groups, cases = 0, read_input(path)
        try:
            for item in cases:
                if isinstance(item, InputStop):
                    break
                groups += 1
                points = list(item.points)
                fast, slow = _run_engine(dcel, points), _run_engine(baseline, points)
                same = fast == slow
                document = build_output(fast[1].diagram)
                digest = hashlib.sha256(serialize_output(document).encode("utf-8")).hexdigest()[:16]
                report.line(
                    f"  {name} 第 {groups:02d} 組：n={len(points)}，事件 {len(fast[0])}，"
                    f"P {len(document.points)}，E {len(document.segments)}，sha256 {digest}，"
                    f"dcel == baseline：{same}"
                )
                if not same:
                    report.fail(f"{name} 第 {groups} 組 dcel 與 baseline 不同")
        finally:
            cases.close()
        if groups != OFFICIAL_GROUPS:
            report.fail(f"{name} 讀到 {groups} 組，預期 {OFFICIAL_GROUPS} 組")


def _step_official_samples(report: _Report, testdata) -> None:
    from voronoi.engines import dcel
    from voronoi.io_formats import build_output, serialize_output

    report.line("[3] 官方 sample：dcel 輸出 token 與期望逐行相同")
    for name in OFFICIAL_SAMPLES:
        path = testdata / name
        if not path.is_file():
            report.fail(f"testdata missing: {name}")
            continue
        expected = _tokens(path.read_text(encoding="utf-8"))
        points = [(int(line[1]), int(line[2])) for line in expected if line[0] == "P"]
        actual = _tokens(serialize_output(build_output(dcel.construct(points).diagram)))
        report.line(f"  {name}：{len(points)} 點，期望 {len(expected)} 行，實際 {len(actual)} 行，相同：{actual == expected}")
        if actual != expected:
            diff = [i + 1 for i in range(max(len(expected), len(actual)))
                    if (expected[i] if i < len(expected) else None) != (actual[i] if i < len(actual) else None)]
            report.fail(f"{name} 輸出 token 不同（第 {diff[:5]} 行）")


def _step_window(report: _Report) -> None:
    import time
    import tkinter

    from gui.app import VoronoiApp

    report.line("[4] 建立 VoronoiApp 視窗")
    root, errors = None, []
    for _ in range(TK_ATTEMPTS):
        try:
            root = tkinter.Tk()
            break
        except tkinter.TclError as error:
            errors.append(str(error).splitlines()[0])
    if errors:
        report.line(f"  Tk() 失敗 {len(errors)} 次：{errors}")
    if root is None:
        report.fail("無法建立 tkinter.Tk()")
        return
    app = VoronoiApp(root)
    try:
        root.update()
        report.line(f"window_ready_epoch={time.time():.3f}")  # 視窗建立完成（供啟動時間量測）
        for _ in range(5):
            root.update()
            time.sleep(0.05)
        canvas = app.canvas
        configured = (int(canvas.cget("width")), int(canvas.cget("height")))
        actual = (canvas.winfo_width(), canvas.winfo_height())
        report.line(f"  畫布 cget：{configured}，winfo：{actual}，視窗：{root.winfo_width()}×{root.winfo_height()}")
        report.line(f"  winfo_fpixels('1i')：{root.winfo_fpixels('1i')}，tk scaling：{root.tk.call('tk', 'scaling')}")
        if configured != (600, 600) or actual != (600, 600):
            report.fail(f"畫布不是 600×600：cget {configured}，winfo {actual}")
        dpi = dpi_awareness()
        report.line(f"  DPI awareness（Tk 建立後）：{dpi}")
        if not _dpi_unaware(dpi):
            report.fail(f"DPI awareness 不是 unaware：{dpi}")
    finally:
        app.close()
    report.line("  視窗已關閉")


def selftest(output_path, testdata=None) -> bool:
    """執行乾淨環境自我檢查並寫入 `output_path`；全部通過回傳 True。`testdata` 預設由 `find_testdata()` 尋找。"""
    import time
    import traceback
    from pathlib import Path

    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    with open(output_path, "w", encoding="utf-8", newline="\n") as stream:
        report = _Report(stream)
        started = time.perf_counter()
        report.line("Voronoi Diagram selftest（VoronoiDiagram）")
        report.line(f"started_epoch={time.time():.3f}")
        testdata = find_testdata() if testdata is None else Path(testdata)
        report.line(f"testdata：{testdata}")
        steps = [("環境", _step_environment, ())]
        if testdata is None:
            report.fail("testdata missing")
        else:
            steps += [("官方測資", _step_official_inputs, (testdata,)),
                      ("官方 sample", _step_official_samples, (testdata,))]
        steps.append(("視窗", _step_window, ()))
        for title, step, args in steps:
            step_started = time.perf_counter()
            try:
                step(report, *args)
            except Exception as error:
                report.line(traceback.format_exc().rstrip())
                report.fail(f"{title}：{type(error).__name__}: {error}")
            report.line(f"  （{time.perf_counter() - step_started:.3f} s）")
        report.line(f"總時間：{time.perf_counter() - started:.3f} s")
        report.line("SELFTEST PASS" if report.failure is None else f"SELFTEST FAIL: {report.failure}")
        return report.failure is None


def run(argv: list[str]) -> int:
    """`--selftest [輸出路徑]` 執行自我檢查（預設 selftest.txt）並回傳退出碼；其他情況開啟 GUI。"""
    if argv and argv[0] == SELFTEST_FLAG:
        return 0 if selftest(argv[1] if len(argv) > 1 else "selftest.txt") else 1
    main()
    return 0


if __name__ == "__main__":
    sys.exit(run(sys.argv[1:]))
