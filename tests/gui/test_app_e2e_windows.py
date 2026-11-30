# Copyright (c) 2026 NitanCos
# NSYSU Design and Analysis of Algorithms — Term Project: Voronoi Diagram (Divide-and-Conquer)

"""Windows 原生 Tk 的端對端 GUI 測試：驅動真正的 `VoronoiApp` 視窗，讀取真實 widget 狀態驗證。

- 只在 Windows 且能建立 `tkinter.Tk()` 時執行；標記 slow，以 `--run-slow` 執行。
- 使用者操作：膠囊按鈕送出 `<Enter>`→`<ButtonPress-1>`→`<ButtonRelease-1>`（同時檢查 hover／pressed
  外觀），畫布以 `event_generate("<Button-1>")` 點選；檔案對話框與訊息框以 monkeypatch 記錄，不彈出視窗。
- 驗證讀取 canvas item（type、fill、dash、width、coords）、按鈕狀態、資訊區與 Listbox，
  並與獨立執行的 `baseline.iter_construct`／`construct` 加上 `drawing_segments` 比對。
- 大量點時只建立點集用 `controller.set_points`（1:1 點選對應另有測試），量測值以 `[e2e]` 前綴印出，
  以 `pytest -rP` 檢視。
"""

import inspect
import statistics
import subprocess
import sys
import textwrap
import time
from collections import Counter
from pathlib import Path
from random import Random

import pytest

pytestmark = [
    pytest.mark.slow,
    pytest.mark.skipif(
        sys.platform != "win32",
        reason="Windows 原生 Tk 端對端測試；其他平台由 test_app_smoke.py 與 WSLg 紀錄涵蓋",
    ),
]

tkinter = pytest.importorskip("tkinter", reason="此 Python 沒有 tkinter")

import _tkinter  # noqa: E402
from tkinter import filedialog, messagebox  # noqa: E402
from tkinter import font as tkfont  # noqa: E402

from gui import theme  # noqa: E402
from gui.app import capsule_points  # noqa: E402
from gui.controller import Action, Mode, Phase, Role  # noqa: E402
from tests.gui.tk_support import create_root  # noqa: E402
from tests.support.fixtures import OFFICIAL, general_points, official_groups  # noqa: E402
from voronoi.clip import drawing_segments  # noqa: E402
from voronoi.engines import baseline  # noqa: E402
from voronoi.io_formats import STOP_MESSAGE, build_output, read_output, serialize_output  # noqa: E402
from voronoi.model import BeforeMerge  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
DIAMOND = [(193, 64), (193, 370), (103, 200), (283, 200)]
SCATTERED = [
    (60, 80), (150, 420), (210, 190), (90, 300), (260, 520), (300, 60), (330, 300), (380, 450),
    (420, 150), (470, 560), (520, 260), (560, 420), (130, 560), (240, 320), (480, 40), (570, 120),
]
# 根 merge 兩側相鄰點 x 相同（lexical 依 y 切分）。
SAME_X = [(300, 100), (300, 250), (300, 400), (300, 520), (150, 300), (450, 300)]
CJK_FAMILIES = ("Microsoft JhengHei", "Microsoft JhengHei UI", "微軟正黑體", "Microsoft YaHei", "Microsoft YaHei UI")
RUN_TIMEOUT = 120.0
HEARTBEAT_MS = 10
# F-W1 修正前（2026-10-17，同一點集）：1500 點心跳間隔中位數 0.181 s、最大 1.594 s。
PRE_FIX_HEARTBEAT_MEDIAN = 0.181


def report(name: str, value) -> None:
    print(f"[e2e] {name}: {value}")


# ---------------------------------------------------------------- fixture


class Dialogs:
    """檔案對話框與訊息框的替身：回傳預先排入的路徑，記錄所有呼叫。"""

    def __init__(self) -> None:
        self.open_paths: list[Path] = []
        self.save_paths: list[Path] = []
        self.calls: list[tuple[str, str | None]] = []
        self.messages: list[tuple[str, str, str]] = []

    def askopenfilename(self, **options):
        self.calls.append(("open", options.get("title")))
        return str(self.open_paths.pop(0)) if self.open_paths else ""

    def asksaveasfilename(self, **options):
        self.calls.append(("save", options.get("title")))
        return str(self.save_paths.pop(0)) if self.save_paths else ""

    def showinfo(self, title, text, **_):
        self.messages.append(("info", title, text))

    def showerror(self, title, text, **_):
        self.messages.append(("error", title, text))

    def unexpected(self, *args, **_):
        raise AssertionError(f"GUI 不應呼叫此訊息框：{args}")

    def errors(self):
        return [message for message in self.messages if message[0] == "error"]


@pytest.fixture
def dialogs(monkeypatch):
    fake = Dialogs()
    monkeypatch.setattr(filedialog, "askopenfilename", fake.askopenfilename)
    monkeypatch.setattr(filedialog, "asksaveasfilename", fake.asksaveasfilename)
    monkeypatch.setattr(messagebox, "showinfo", fake.showinfo)
    monkeypatch.setattr(messagebox, "showerror", fake.showerror)
    for name in ("showwarning", "askyesno", "askokcancel", "askquestion"):
        monkeypatch.setattr(messagebox, name, fake.unexpected)
    return fake


@pytest.fixture
def app(dialogs):
    root = create_root(tkinter)
    from gui.app import VoronoiApp

    root.geometry("+40+40")
    application = VoronoiApp(root)
    application.dialogs = dialogs
    root.deiconify()
    root.lift()
    pump(root)
    yield application
    try:
        exists = root.winfo_exists()
    except tkinter.TclError:
        exists = False
    if exists:
        application.close()


# ---------------------------------------------------------------- 操作


def pump(root, times: int = 3) -> None:
    """非 Run 期間使用。Run 期間 `update()` 會持續觸發每批重新排程的 after，直到 Run 結束才返回，
    因此 Run 期間改用 `step_events`／`run_until_done`（逐一處理事件，同 mainloop）。"""
    for _ in range(times):
        root.update()


def step_events(app, seconds: float) -> None:
    """以 dooneevent 逐一處理事件約 seconds 秒（同 mainloop），或直到 Run 結束。"""
    deadline = time.perf_counter() + seconds
    while app.controller.running and time.perf_counter() < deadline:
        app.root.tk.dooneevent(_tkinter.DONT_WAIT)


def press(app, action: Action) -> None:
    """模擬滑鼠移入、按下、放開（點擊完成後移出）；同時檢查 hover／pressed 外觀。

    event_generate 會同步執行綁定；之後只 update_idletasks 重繪，不觸發 Run 的 after 排程。
    """
    button = app.buttons[action]
    assert button.state != "disabled", f"{action.value} 為停用狀態"
    width, height = button.size
    x, y = width // 2, height // 2
    button.event_generate("<Enter>", x=x, y=y)
    app.root.update_idletasks()
    assert button.state == "hover"
    assert polygon_fill(button) == button.palette["hover"][0]
    button.event_generate("<ButtonPress-1>", x=x, y=y)
    app.root.update_idletasks()
    assert button.state == "pressed"
    assert polygon_fill(button) == button.palette["pressed"][0]
    button.event_generate("<ButtonRelease-1>", x=x, y=y)
    button.event_generate("<Leave>", x=width + 5, y=y)
    app.root.update_idletasks()


def click(app, x: int, y: int) -> None:
    app.canvas.event_generate("<Button-1>", x=x, y=y)
    app.root.update_idletasks()


def run_until_done(app, timeout: float = RUN_TIMEOUT, during=None):
    """以 dooneevent 逐一處理事件（同 mainloop）直到 Run 結束，並確認全程使用同一個 generator。

    during：Run 尚未結束時，每處理一個事件後呼叫一次（檢查執行中的畫面）。
    回傳 (每次 dooneevent 的處理時間, 10 ms UI 心跳的實際間隔)。
    """
    controller = app.controller
    generator = controller.generator
    beats: list[float] = []

    def beat():
        beats.append(time.perf_counter())
        if controller.running:
            app.root.after(HEARTBEAT_MS, beat)

    beat()
    durations = []
    deadline = time.perf_counter() + timeout
    while controller.running:
        start = time.perf_counter()
        app.root.tk.dooneevent(_tkinter.ALL_EVENTS)
        durations.append(time.perf_counter() - start)
        if controller.running:
            assert controller.generator is generator
            if during is not None:
                during()
        assert time.perf_counter() < deadline, "Run 逾時"
    pump(app.root)
    assert controller.mode is Mode.DONE, app.status.cget("text")
    if generator is not None:
        assert controller.generator is generator
    return durations, [b - a for a, b in zip(beats, beats[1:])]


def set_points(app, points, source: str = "e2e") -> None:
    app.render(app.controller.set_points(points, source))
    app.root.update()


# ---------------------------------------------------------------- 讀取 widget


def polygon_fill(button) -> str:
    polygons = [item for item in button.find_all() if button.type(item) == "polygon"]
    return button.itemcget(polygons[0], "fill").upper()


def items(canvas):
    found = []
    for item in canvas.find_all():
        kind = canvas.type(item)
        entry = {"type": kind, "coords": tuple(canvas.coords(item))}
        for option in ("fill", "outline", "dash", "width", "text"):
            try:
                entry[option] = canvas.itemcget(item, option)
            except tkinter.TclError:
                entry[option] = None
        entry["fill"] = (entry["fill"] or "").upper()
        entry["outline"] = (entry["outline"] or "").upper()
        found.append(entry)
    return found


def centers(entries, kind: str, fill: str):
    return [
        ((e["coords"][0] + e["coords"][2]) / 2, (e["coords"][1] + e["coords"][3]) / 2)
        for e in entries if e["type"] == kind and e["fill"] == fill.upper()
    ]


def lines(entries, fill: str, width: float, dash: str = ""):
    return [
        e["coords"] for e in entries
        if e["type"] == "line" and e["fill"] == fill.upper()
        and float(e["width"]) == width and (e["dash"] or "") == dash
    ]


def as_counter(segments) -> Counter:
    return Counter(tuple(round(value, 6) for value in segment) for segment in segments)


def expected_segments(edges) -> Counter:
    return as_counter((x1, y1, x2, y2) for (x1, y1), (x2, y2) in drawing_segments(edges))


def hull_items(app, color: str) -> list[tuple]:
    """畫布上 tag 為 hull、指定顏色的折線座標；同時確認是 HULL_WIDTH 的點狀虛線（P4-D1）。"""
    found = []
    for item in app.canvas.find_withtag("hull"):
        if app.canvas.itemcget(item, "fill").upper() != color.upper():
            continue
        assert float(app.canvas.itemcget(item, "width")) == theme.HULL_WIDTH
        assert app.canvas.itemcget(item, "dash") == dash_text(theme.HULL_DASH)
        found.append(tuple(round(value, 6) for value in app.canvas.coords(item)))
    return found


def expected_hull_items(diagram) -> list[tuple]:
    """由 `VoronoiDiagram.hull` 推導：≥3 點為封閉折線（回到起點），2 點為線段，1 點不畫。"""
    vertices = [diagram.points[i] for i in diagram.hull]
    if len(vertices) < 2:
        return []
    if len(vertices) >= 3:
        vertices.append(vertices[0])
    return [tuple(round(float(value), 6) for point in vertices for value in point)]


def dash_text(dash) -> str:
    return " ".join(str(value) for value in dash)


def info(app, key: str) -> str:
    return app.info_values[key].cget("text")


def enabled_actions(app) -> set[Action]:
    return {action for action, button in app.buttons.items() if button.state != "disabled"}


def assert_final_diagram(app, points) -> None:
    """畫布只有黑色 VD 與近黑站點；等於獨立執行 construct 的 drawing_segments。"""
    diagram = baseline.construct(points).diagram
    entries = items(app.canvas)
    drawn = lines(entries, theme.COLOR_DIAGRAM, theme.DIAGRAM_WIDTH)
    assert as_counter(drawn) == expected_segments(diagram.edges)
    sites = sorted(centers(entries, "oval", theme.COLOR_SITE))
    assert sites == sorted(diagram.points[i] for i in diagram.site_ids)
    assert len(entries) == len(drawn) + len(sites), "最終結果不應有分割線、HP 或其他項目"


# ---------------------------------------------------------------- 1. 開窗


def test_tk_window_opens_and_closes_in_subprocess():
    """近似 `python -m tkinter`：開一個含中文標籤的 Tk 視窗，自動 destroy 後正常結束。"""
    script = (
        "import tkinter; r = tkinter.Tk(); tkinter.Label(r, text='中文標籤 Tk').pack(); "
        "r.after(300, r.destroy); r.mainloop(); print('closed', tkinter.TkVersion)"
    )
    done = subprocess.run(
        [sys.executable, "-X", "utf8", "-c", script], capture_output=True, text=True,
        encoding="utf-8", timeout=60,
    )
    assert done.returncode == 0, done.stderr
    assert done.stdout.strip() == "closed 8.6"


# ---------------------------------------------------------------- 2. 字型與 DPI


def test_chinese_font_is_available_and_texts_fit(app):
    families = set(tkfont.families(app.root))
    cjk = sorted(name for name in families if name in CJK_FAMILIES)
    report("CJK families", cjk)
    assert cjk, "找不到 Microsoft JhengHei／YaHei 等中文字型"
    font = app.font
    actual = font.actual()
    report("TkDefaultFont", actual)
    report("linespace", font.metrics("linespace"))
    assert actual["family"] in families

    linespace = font.metrics("linespace")
    for text in ("載", "讀入點數為零，檔案測試停止"):
        width = font.measure(text)
        escaped = font.measure(text.encode("unicode_escape").decode("ascii"))
        report(f"measure {text!r}", (width, escaped))
        assert 0.5 * linespace * len(text) <= width <= 1.5 * linespace * len(text)
        assert width < 0.5 * escaped, "中文字寬接近 \\uXXXX 跳脫序列長度"

    for action, button in app.buttons.items():
        width, height = button.size
        text_width = font.measure(button.text)
        report(f"button {action.value}", f"text {text_width}px / button {width}x{height}px")
        assert text_width <= width - height, f"{action.value} 文字超出膠囊直線段"
        text_items = [item for item in button.find_all() if button.type(item) == "text"]
        x0, _, x1, _ = button.bbox(text_items[0])
        assert 0 <= x0 and x1 <= width

    chip = app.mode_chip
    for mode in Mode:
        assert font.measure(mode.value) <= int(chip.cget("width"))


def rgb(color: str) -> tuple[int, int, int]:
    return tuple(int(color[i:i + 2], 16) for i in (1, 3, 5))


def button_parts(button):
    polygons = [item for item in button.find_all() if button.type(item) == "polygon"]
    body, outline = polygons
    gloss = button.find_withtag("gloss")
    return body, outline, gloss


def test_pill_buttons_are_capsules_with_gloss_and_distinct_hover(app):
    button = app.buttons[Action.LOAD_INPUT]
    width, height = button.size
    body, outline, gloss = button_parts(button)
    coords = button.coords(body)
    expected = capsule_points(1, 1, width - 1, height - 1)
    assert coords == pytest.approx(expected, abs=1e-6)
    # 真正膠囊：最左／最右點在垂直中線，圓角半徑＝高度一半。
    xs, ys = coords[0::2], coords[1::2]
    assert min(xs) == pytest.approx(1) and ys[xs.index(min(xs))] == pytest.approx(height / 2)
    assert max(xs) == pytest.approx(width - 1) and ys[xs.index(max(xs))] == pytest.approx(height / 2)

    normal_fill, normal_outline, _ = theme.BUTTON["normal"]
    assert button.itemcget(body, "fill").upper() == normal_fill
    assert gloss, "normal 狀態應有上半部高光漸層"
    for item in gloss:
        _, y0, _, y1 = button.coords(item)
        assert y0 == y1 < height / 2
        assert all(a >= b for a, b in zip(rgb(button.itemcget(item, "fill")), rgb(normal_fill)))

    x, y = width // 2, height // 2
    button.event_generate("<Enter>", x=x, y=y)
    app.root.update_idletasks()
    body, outline, gloss = button_parts(button)
    hover_fill, hover_outline, _ = theme.BUTTON["hover"]
    assert button.itemcget(body, "fill").upper() == hover_fill
    assert button.itemcget(outline, "outline").upper() == hover_outline == theme.BUTTON_ACCENT["normal"][0]
    assert sum(abs(a - b) for a, b in zip(rgb(hover_fill), rgb(normal_fill))) >= 30
    assert hover_outline != normal_outline and gloss
    report("hover 與 normal 底色差（RGB 絕對差總和）",
           sum(abs(a - b) for a, b in zip(rgb(hover_fill), rgb(normal_fill))))

    button.event_generate("<ButtonPress-1>", x=x, y=y)
    app.root.update_idletasks()
    assert button.state == "pressed" and not button_parts(button)[2], "pressed 不畫高光"
    button.event_generate("<Leave>", x=width + 5, y=y)
    app.root.update_idletasks()
    assert button.state == "normal"

    disabled = app.buttons[Action.NEXT_CASE]
    body, _, gloss = button_parts(disabled)
    assert disabled.state == "disabled" and not gloss
    assert disabled.itemcget(body, "fill").upper() == theme.BUTTON["disabled"][0]


def test_panels_have_half_white_inner_outline(app):
    backdrop = app.backdrop
    inner = [
        item for item in backdrop.find_all()
        if backdrop.type(item) == "polygon" and backdrop.itemcget(item, "outline").upper() == theme.PANEL_INNER_OUTLINE
        and backdrop.itemcget(item, "fill") == ""
    ]
    assert len(inner) == 2
    assert theme.PANEL_INNER_OUTLINE == theme.mix(theme.PANEL_FILL, "#FFFFFF", 0.5)


def legend_texts(app) -> list[str]:
    legend = app.legend
    return [legend.itemcget(item, "text") for item in legend.find_all() if legend.type(item) == "text"]


def test_legend_follows_mode_and_sites_are_near_black(app, dialogs):
    assert theme.COLOR_SITE.upper() != theme.COLOR_LEFT.upper()
    assert max(rgb(theme.COLOR_SITE)) <= 0x30, "站點應為近黑色"
    assert legend_texts(app) == ["站點"]
    for x, y in DIAMOND:
        click(app, x, y)
    assert legend_texts(app) == ["站點"]
    assert centers(items(app.canvas), "oval", theme.COLOR_LEFT) == []
    press(app, Action.STEP)  # P4-D1：圖例依 Step 的三段切換
    assert legend_texts(app) == ["S_L", "S_R", "S_L hull", "S_R hull", "分割"]
    press(app, Action.STEP)
    assert legend_texts(app) == ["S_L", "S_R", "S_L hull", "S_R hull", "本次 HP", "分割"]
    press(app, Action.STEP)
    assert legend_texts(app) == ["S_L", "S_R", "本次 HP", "合併後 hull"]
    legend_lines = {(app.legend.itemcget(i, "fill").upper(), app.legend.itemcget(i, "dash"))
                    for i in app.legend.find_all() if app.legend.type(i) == "line"}
    assert (theme.COLOR_HULL_MERGED.upper(), dash_text(theme.HULL_DASH)) in legend_lines
    assert all(app.legend.bbox(i)[2] <= int(app.legend.cget("width")) for i in app.legend.find_all())
    press(app, Action.RUN)
    run_until_done(app)
    assert legend_texts(app) == ["站點", "Voronoi 邊"]
    assert centers(items(app.canvas), "oval", theme.COLOR_LEFT) == []
    legend_sites = [i for i in app.legend.find_all() if app.legend.type(i) == "oval"]
    assert [app.legend.itemcget(i, "fill").upper() for i in legend_sites] == [theme.COLOR_SITE.upper()]
    dialogs.open_paths.append(OFFICIAL / "sample_a.txt")
    press(app, Action.LOAD_OUTPUT)
    assert legend_texts(app) == ["站點", "Voronoi 邊"]
    click(app, 30, 30)
    assert legend_texts(app) == ["站點"]


def test_mixed_text_uses_half_width_parentheses(app, dialogs):
    for x, y in SCATTERED:
        click(app, x, y)
    assert info(app, "count") == "16 (不重複 16)"
    press(app, Action.STEP)
    assert info(app, "split").endswith(" (S_L 在左、S_R 在右)")
    set_points(app, general_points(Random(3), 400))
    press(app, Action.RUN)
    chip = app.mode_chip
    chip_text = [chip.itemcget(i, "text") for i in chip.find_all() if chip.type(i) == "text"]
    assert app.controller.running and chip_text == ["Run (執行中)"]
    press(app, Action.CLEAR)
    dialogs.open_paths.append(OFFICIAL / "sample_b.txt")
    press(app, Action.LOAD_OUTPUT)
    assert app.status.cget("text").endswith("20 個 E (不重新計算)")
    for label in app.info_values.values():
        assert "（" not in label.cget("text") and "）" not in label.cget("text")


def side_fits(app) -> None:
    """側欄所有資訊值不超出欄位；Listbox 仍有可見高度。"""
    app.root.update_idletasks()
    side = app.point_list.master.master
    side_width, side_height = side.winfo_width(), side.winfo_height()
    for key, label in app.info_values.items():
        right = label.winfo_x() + label.winfo_width() + label.master.winfo_x()
        assert label.winfo_reqwidth() <= label.winfo_width() + 1, f"{key} 被截斷：{label.cget('text')}"
        assert right <= side_width, f"{key} 超出側欄：{label.cget('text')}"
    box = app.point_list.master
    assert box.winfo_y() + box.winfo_height() <= side_height
    assert app.point_list.winfo_height() >= 5 * app.font.metrics("linespace"), "點座標列表被擠壓"
    assert app.status.winfo_reqwidth() <= side_width


def test_side_panel_values_fit_in_long_states(app, dialogs):
    set_points(app, SAME_X, "測資第 20 組（已加點）")
    side_fits(app)
    # P4-D1：每次 merge 三段 Step；根 merge 的 Phase A 在第 3(M−1)+1 次。
    for _ in range(3 * (len(SAME_X) - 2) + 1):
        press(app, Action.STEP)
    assert app.controller.paused.depth == 0
    assert "依 y 切分" in info(app, "split")
    report("split text", info(app, "split"))
    side_fits(app)
    for _ in range(2):  # 根 merge 的 Phase B、C：狀態列與 merge 進度最長
        press(app, Action.STEP)
        report("root phase status / merge", (app.status.cget("text"), info(app, "merge")))
        side_fits(app)
    dialogs.open_paths.append(OFFICIAL / "vd_testdata.in")
    press(app, Action.LOAD_INPUT)
    for _ in range(18):
        press(app, Action.NEXT_CASE)
    press(app, Action.STEP)
    side_fits(app)


def test_dpi_canvas_pixels_and_click_mapping_are_one_to_one(app):
    root = app.root
    report("winfo_fpixels('1i')", root.winfo_fpixels("1i"))
    report("tk scaling", root.tk.call("tk", "scaling"))
    report("screen", (root.winfo_screenwidth(), root.winfo_screenheight()))
    report("root size", (root.winfo_width(), root.winfo_height()))
    canvas = app.canvas
    assert (canvas.winfo_width(), canvas.winfo_height()) == (600, 600)
    assert int(canvas.cget("highlightthickness")) == 0 and int(canvas.cget("borderwidth")) == 0
    # 畫布在玻璃面板內側：位移等於 margin＋padding，面板不改變畫布尺寸。
    offset = theme.WINDOW_MARGIN + theme.PANEL_PADDING
    assert canvas.winfo_rootx() - app.backdrop.winfo_rootx() == offset
    assert canvas.winfo_rooty() - app.backdrop.winfo_rooty() == offset

    click(app, 100, 200)
    assert app.controller.points == [(100, 200)]
    assert centers(items(canvas), "oval", theme.COLOR_SITE) == [(100.0, 200.0)]
    assert app.point_list.get(0, "end") == ("   1   (100, 200)",)
    for x, y in ((0, 0), (599, 599), (37, 451)):
        click(app, x, y)
        assert app.controller.points[-1] == (x, y)


# ---------------------------------------------------------------- 3. 滑鼠新增點


def test_click_clamps_duplicates_and_resets_construction(app):
    click(app, -7, 615)
    click(app, 650, -3)
    assert app.controller.points == [(0, 600), (600, 0)]
    click(app, 250, 250)
    click(app, 250, 250)
    assert info(app, "count") == "4 (不重複 3)"
    assert app.point_list.size() == 4
    press(app, Action.STEP)
    press(app, Action.STEP)  # P4-D1：第 2 次 Step 為第 1 次 merge 的 Phase B
    assert app.controller.merges_done == 1 and info(app, "merge") == "1 / 2 (畫出 HP)"
    generator = app.controller.generator
    click(app, 300, 300)
    assert inspect.getgeneratorstate(generator) == inspect.GEN_CLOSED
    assert app.controller.generator is None and info(app, "merge") == "0 / 3"
    entries = items(app.canvas)
    assert all(e["type"] == "oval" for e in entries) and len(entries) == 5
    press(app, Action.CLEAR)
    assert app.canvas.find_all() == () and info(app, "merge") == "0 / 0" and app.point_list.size() == 0


# ---------------------------------------------------------------- 4. Step


def test_step_pauses_show_roles_split_hp_and_info(app):
    for x, y in SCATTERED:
        click(app, x, y)
    events = list(baseline.iter_construct(SCATTERED))
    befores = [event for event in events if isinstance(event, BeforeMerge)]
    total = len(set(SCATTERED)) - 1
    hp_style = (theme.COLOR_HP, theme.HP_WIDTH, dash_text(theme.HP_DASH))
    for index, event in enumerate(befores):
        after = events[events.index(event) + 1]
        points = event.left.points
        used = set(event.left.site_ids) | set(event.right.site_ids)
        left_ids, right_ids = set(event.left.site_ids), set(event.right.site_ids)
        for phase in Phase:  # P4-D1：A 合併前、B 畫出 HP、C 擦除後
            press(app, Action.STEP)
            assert app.controller.mode is Mode.STEP and app.controller.phase is phase
            entries = items(app.canvas)
            assert sorted(centers(entries, "oval", theme.COLOR_LEFT)) == sorted(
                points[i] for i in event.left.site_ids
            )
            assert sorted(centers(entries, "rectangle", theme.COLOR_RIGHT)) == sorted(
                points[i] for i in event.right.site_ids
            )
            assert sorted(centers(entries, "oval", theme.COLOR_OTHER_FILL)) == sorted(
                p for i, p in enumerate(points) if i not in used
            )
            assert info(app, "merge") == f"{index + 1} / {total} ({phase.value})"
            assert info(app, "depth") == str(event.depth)
            assert info(app, "sizes") == f"{len(event.left.site_ids)} / {len(event.right.site_ids)}"
            hp = lines(entries, *hp_style)
            split_lines = lines(entries, theme.COLOR_SPLIT, theme.SPLIT_WIDTH, dash_text(theme.SPLIT_DASH))
            if phase is Phase.AFTER:
                assert app.status.cget("text").endswith(f"第 {index + 1} 次 merge：擦除後")
                edges = after.diagram.edges
                assert as_counter(lines(entries, theme.COLOR_LEFT, theme.SUBDIAGRAM_WIDTH)) == expected_segments(
                    tuple(e for e in edges if {e.site_a, e.site_b} <= left_ids)
                )
                assert as_counter(lines(entries, theme.COLOR_RIGHT, theme.SUBDIAGRAM_WIDTH)) == expected_segments(
                    tuple(e for e in edges if {e.site_a, e.site_b} <= right_ids)
                )
                assert as_counter(hp) == expected_segments(after.hp)
                assert split_lines == []
                assert hull_items(app, theme.COLOR_HULL_MERGED) == expected_hull_items(after.diagram)
                assert hull_items(app, theme.COLOR_HULL_LEFT) == hull_items(app, theme.COLOR_HULL_RIGHT) == []
                continue
            assert as_counter(lines(entries, theme.COLOR_LEFT, theme.SUBDIAGRAM_WIDTH)) == expected_segments(
                event.left.edges
            )
            assert as_counter(lines(entries, theme.COLOR_RIGHT, theme.SUBDIAGRAM_WIDTH)) == expected_segments(
                event.right.edges
            )
            if phase is Phase.BEFORE:
                assert app.status.cget("text").endswith(f"第 {index + 1} 次 merge 前暫停")
                assert hp == []
            else:
                assert app.status.cget("text").endswith(f"第 {index + 1} 次 merge：畫出 HP (尚未擦除)")
                assert hp and as_counter(hp) == expected_segments(after.hp)
            (lx, _), (rx, _) = points[event.split.left_site], points[event.split.right_site]
            split_x = (lx + rx) / 2
            assert split_lines == [(split_x, 0.0, split_x, 600.0)]
            assert hull_items(app, theme.COLOR_HULL_LEFT) == expected_hull_items(event.left)
            assert hull_items(app, theme.COLOR_HULL_RIGHT) == expected_hull_items(event.right)
            assert hull_items(app, theme.COLOR_HULL_MERGED) == []
    press(app, Action.STEP)
    assert app.controller.mode is Mode.DONE and info(app, "merge") == f"{total} / {total}"
    assert_final_diagram(app, SCATTERED)


def test_same_x_split_shows_diamond_marker_and_text(app):
    for x, y in SAME_X:
        click(app, x, y)
    total = len(SAME_X) - 1
    for _ in range(3 * (total - 1) + 1):  # P4-D1：根 merge 的 Phase A
        press(app, Action.STEP)
    paused = app.controller.paused
    assert paused.depth == 0 and app.controller.merges_done == total - 1
    entries = items(app.canvas)
    assert lines(entries, theme.COLOR_SPLIT, theme.SPLIT_WIDTH, dash_text(theme.SPLIT_DASH)) == [
        (300.0, 0.0, 300.0, 600.0)
    ]
    assert lines(entries, theme.COLOR_SPLIT, theme.MARKER_BAR_WIDTH) == [
        (300.0 - theme.MARKER_HALF_BAR, 325.0, 300.0 + theme.MARKER_HALF_BAR, 325.0)
    ]
    diamonds = [e for e in entries if e["type"] == "polygon" and e["outline"] == theme.COLOR_SPLIT.upper()]
    d = theme.MARKER_DIAMOND
    assert [e["coords"] for e in diamonds] == [(300.0, 325.0 - d, 300.0 + d, 325.0, 300.0, 325.0 + d, 300.0 - d, 325.0)]
    assert [e["text"] for e in entries if e["type"] == "text"] == ["依 y 切分"]
    assert info(app, "split").startswith("x = 300 上依 y 切分於 y = 325")


# ---------------------------------------------------------------- 5～7. Run


def test_step_then_run_matches_direct_run_with_same_generator(app):
    for x, y in SCATTERED:
        click(app, x, y)
    press(app, Action.RUN)
    run_until_done(app)
    direct = items(app.canvas)
    assert_final_diagram(app, SCATTERED)

    press(app, Action.CLEAR)
    for x, y in SCATTERED:
        click(app, x, y)
    for _ in range(4):
        press(app, Action.STEP)
    generator = app.controller.generator
    assert inspect.getgeneratorstate(generator) == inspect.GEN_SUSPENDED
    press(app, Action.RUN)
    run_until_done(app)
    assert app.controller.generator is generator
    assert inspect.getgeneratorstate(generator) == inspect.GEN_CLOSED
    assert items(app.canvas) == direct


def test_run_disables_mutating_buttons_and_clear_aborts(app):
    points = general_points(Random(1040), 700)
    set_points(app, points)
    before = items(app.canvas)
    press(app, Action.RUN)
    step_events(app, 0.2)
    controller = app.controller
    assert controller.running, "Run 在第一批就結束，無法檢查執行中狀態"
    assert enabled_actions(app) == {Action.CLEAR}
    for action, button in app.buttons.items():
        assert button.cget("cursor") == (theme.CURSOR_ENABLED if action is Action.CLEAR else theme.CURSOR_DISABLED)
    assert app.canvas.cget("cursor") == "watch"
    assert items(app.canvas) == before, "執行中不畫部分結果"
    click(app, 10, 10)
    assert len(controller.points) == len(points)
    generator = controller.generator
    press(app, Action.CLEAR)
    assert inspect.getgeneratorstate(generator) == inspect.GEN_CLOSED
    assert controller.mode is Mode.EDIT and controller.generator is None and app._after_id is None
    assert app.status.cget("text") == "已中止 Run 並清除"
    pump(app.root, 20)
    assert not controller.running and controller.merges_done == 0 and app.canvas.find_all() == ()


def test_restart_after_done_on_step_and_run(app):
    for x, y in DIAMOND:
        click(app, x, y)
    press(app, Action.RUN)
    run_until_done(app)
    first = app.controller.generator
    press(app, Action.STEP)
    assert app.status.cget("text").startswith("重新開始；Step")
    assert app.controller.mode is Mode.STEP and app.controller.generator is not first
    assert info(app, "merge") == f"1 / {len(DIAMOND) - 1} (合併前)"  # P4-D1：Step 中顯示正在進行的 merge 與段落
    assert app.controller.merges_done == 0
    press(app, Action.RUN)
    run_until_done(app)
    assert not app.status.cget("text").startswith("重新開始")
    press(app, Action.RUN)
    run_until_done(app)
    assert app.status.cget("text").startswith("重新開始；建構完成")
    assert_final_diagram(app, DIAMOND)


# ---------------------------------------------------------------- 8. 多組測資


@pytest.mark.parametrize("name", ["vd_testdata.in", "vd_testdata_pure.in"])
def test_official_input_runs_all_groups_and_stops_at_zero(app, dialogs, name):
    groups = official_groups(name)
    assert len(groups) == 20
    dialogs.open_paths.append(OFFICIAL / name)
    press(app, Action.LOAD_INPUT)
    for number, group in enumerate(groups, 1):
        assert info(app, "source") == f"測資第 {number} 組"
        assert tuple(app.controller.points) == group.points
        assert app.point_list.size() == len(group.points)
        press(app, Action.RUN)
        run_until_done(app)
        assert_final_diagram(app, group.points)
        assert Action.NEXT_CASE in enabled_actions(app)
        press(app, Action.NEXT_CASE)
    assert dialogs.messages == [("info", "下一組", STOP_MESSAGE)]
    assert app.status.cget("text") == STOP_MESSAGE
    assert Action.NEXT_CASE not in enabled_actions(app)
    assert dialogs.errors() == []


def test_clear_keeps_input_file_and_next_case_works(app, dialogs):
    groups = official_groups()
    dialogs.open_paths.append(OFFICIAL / "vd_testdata.in")
    press(app, Action.LOAD_INPUT)
    click(app, 5, 5)
    assert info(app, "source") == "測資第 1 組（已加點）"
    press(app, Action.CLEAR)
    assert Action.NEXT_CASE in enabled_actions(app) and app.canvas.find_all() == ()
    press(app, Action.NEXT_CASE)
    assert info(app, "source") == "測資第 2 組"
    assert tuple(app.controller.points) == groups[1].points


# ---------------------------------------------------------------- 9. 輸出檔


def test_save_output_round_trip_and_text_format(app, dialogs, tmp_path):
    group = official_groups()[18]
    assert len(group.points) == 12
    set_points(app, group.points)
    press(app, Action.SAVE_OUTPUT)
    assert dialogs.calls == [] and dialogs.messages[-1][:2] == ("info", "無法儲存")
    assert "尚未完成建構" in dialogs.messages[-1][2]
    press(app, Action.STEP)
    press(app, Action.SAVE_OUTPUT)
    assert dialogs.calls == [] and "尚未完成建構" in dialogs.messages[-1][2]

    press(app, Action.RUN)
    run_until_done(app)
    target = tmp_path / "out.txt"
    dialogs.save_paths.append(target)
    press(app, Action.SAVE_OUTPUT)
    assert dialogs.calls == [("save", "儲存輸出檔")]
    assert app.status.cget("text") == "已儲存輸出檔 out.txt"
    data = target.read_bytes()
    assert b"\r" not in data and data.endswith(b"\n") and not data.endswith(b"\n\n")
    for line in data.decode("utf-8").split("\n")[:-1]:
        assert line == line.rstrip() and line[0] in "PE"
    expected = build_output(baseline.construct(group.points).diagram)
    assert read_output(target) == expected
    assert data.decode("utf-8") == serialize_output(expected)
    assert dialogs.errors() == []


@pytest.mark.parametrize("name", ["sample_a.txt", "sample_b.txt"])
def test_load_output_draws_without_recomputing(app, dialogs, monkeypatch, name):
    def forbidden(*_args, **_kwargs):
        raise AssertionError("載入輸出檔不得重新計算")

    monkeypatch.setattr(baseline, "iter_construct", forbidden)
    monkeypatch.setattr(baseline, "construct", forbidden)
    document = read_output(OFFICIAL / name)
    dialogs.open_paths.append(OFFICIAL / name)
    press(app, Action.LOAD_OUTPUT)
    assert app.controller.mode is Mode.OUTPUT and dialogs.messages == []
    entries = items(app.canvas)
    drawn = lines(entries, theme.COLOR_DIAGRAM, theme.DIAGRAM_WIDTH)
    assert as_counter(drawn) == as_counter(document.segments)
    assert sorted(centers(entries, "oval", theme.COLOR_SITE)) == sorted(document.points)
    assert len(entries) == len(drawn) + len(document.points)
    assert {Action.STEP, Action.RUN}.isdisjoint(enabled_actions(app))
    assert info(app, "source") == f"輸出檔 {name}"
    press(app, Action.SAVE_OUTPUT)
    assert "載入的輸出檔" in dialogs.messages[-1][2]
    click(app, 40, 50)
    assert app.controller.mode is Mode.EDIT and app.controller.points == [(40, 50)]
    assert centers(items(app.canvas), "oval", theme.COLOR_SITE) == [(40.0, 50.0)]
    dialogs.open_paths.append(OFFICIAL / name)
    press(app, Action.LOAD_OUTPUT)
    press(app, Action.CLEAR)
    assert app.controller.mode is Mode.EDIT and app.canvas.find_all() == ()


# ---------------------------------------------------------------- 10. 錯誤路徑


def test_malformed_files_show_errors_without_partial_drawing(app, dialogs, tmp_path):
    for x, y in DIAMOND:
        click(app, x, y)
    press(app, Action.RUN)
    run_until_done(app)
    before = items(app.canvas)

    bad_input = tmp_path / "bad.in"
    bad_input.write_bytes(b"3\n10 20\nabc def\n30 40\n0\n")
    dialogs.open_paths.append(bad_input)
    press(app, Action.LOAD_INPUT)
    assert dialogs.messages[-1][:2] == ("error", "測資檔格式錯誤") and "第 3 行" in dialogs.messages[-1][2]
    assert items(app.canvas) == before and Action.NEXT_CASE not in enabled_actions(app)

    second_bad = tmp_path / "second_bad.in"
    second_bad.write_bytes(b"2\n10 20\n30 40\n2\n50 60\n700 1\n0\n")
    dialogs.open_paths.append(second_bad)
    press(app, Action.LOAD_INPUT)
    assert app.controller.points == [(10, 20), (30, 40)]
    shown = items(app.canvas)
    press(app, Action.NEXT_CASE)
    assert dialogs.messages[-1][0] == "error" and "[0,600]" in dialogs.messages[-1][2]
    assert items(app.canvas) == shown and app.controller.points == [(10, 20), (30, 40)]

    bad_output = tmp_path / "bad.txt"
    bad_output.write_text("P 1 2\nE 1 2 3\nP 5 5\n", encoding="utf-8")
    dialogs.open_paths.append(bad_output)
    press(app, Action.LOAD_OUTPUT)
    assert dialogs.messages[-1][:2] == ("error", "輸出檔格式錯誤") and "第 2 行" in dialogs.messages[-1][2]
    assert items(app.canvas) == shown and app.controller.mode is Mode.EDIT

    press(app, Action.CLEAR)
    press(app, Action.SAVE_OUTPUT)
    assert dialogs.messages[-1][:2] == ("info", "無法儲存") and ("save", "儲存輸出檔") not in dialogs.calls
    click(app, 123, 321)
    assert app.controller.points == [(123, 321)]


# ---------------------------------------------------------------- 11. 列表、回應性與關閉


def test_point_list_scrolls_without_widening_side_panel(app):
    side = app.point_list.master.master
    width_before, root_before = side.winfo_width(), app.root.winfo_width()
    points = general_points(Random(7), 150)
    set_points(app, points)
    assert app.point_list.size() == 150
    assert app.point_list.yview()[1] < 1.0
    app.point_list.yview_moveto(1.0)
    app.root.update()
    assert app.point_list.yview()[1] == 1.0
    assert side.winfo_width() == width_before and app.root.winfo_width() == root_before
    side_fits(app)


def test_large_run_responsiveness_without_canvas_redraw(app, monkeypatch):
    """F-W1 regression：Run 期間畫布 item 不重建、cursor 不重設；1500 點心跳中位數須明顯低於修正前。"""
    points = general_points(Random(153040064), 1500)
    set_points(app, points)
    items_before = app.canvas.find_all()
    assert len(items_before) == 1500
    draws, cursor_sets = [], []
    original_draw, original_configure = app._draw, app.canvas.configure

    def counting_draw(drawing):
        draws.append(app.controller.running)
        original_draw(drawing)

    def counting_configure(*args, **options):
        if "cursor" in options:
            cursor_sets.append(options["cursor"])
        return original_configure(*args, **options)

    monkeypatch.setattr(app, "_draw", counting_draw)
    monkeypatch.setattr(app.canvas, "configure", counting_configure)

    def unchanged_canvas():
        assert app.canvas.find_all() == items_before, "Run 期間畫布 item 被重建"

    started = time.perf_counter()
    press(app, Action.RUN)
    durations, beats = run_until_done(app, during=unchanged_canvas)
    elapsed = time.perf_counter() - started
    assert app.controller.merges_done == len(points) - 1
    assert draws == [False], "畫布只應在完成時重畫一次"
    assert cursor_sets == ["watch", "crosshair"], "cursor 只應在進入／離開 Run 時各設定一次"
    median = statistics.median(beats)
    report("1500 點 Run 總時間 (s)", round(elapsed, 3))
    report("dooneevent 次數", len(durations))
    report("單一事件處理時間 中位數／最大 (s)", (round(statistics.median(durations), 4), round(max(durations), 4)))
    report(f"{HEARTBEAT_MS} ms 心跳次數", len(beats))
    report("心跳間隔 中位數／最大 (s)", (round(median, 4), round(max(beats), 4)))
    report("修正前心跳中位數 (s)", PRE_FIX_HEARTBEAT_MEDIAN)
    assert median < 0.5 * PRE_FIX_HEARTBEAT_MEDIAN, "心跳中位數沒有明顯低於 F-W1 修正前"


def test_closing_window_during_run_exits_process(tmp_path):
    """以 Win32 WM_CLOSE 關閉執行中的視窗：程序正常結束，generator 與測資檔已關閉。"""
    script = tmp_path / "close_during_run.py"
    script.write_text(textwrap.dedent(f"""
        import ctypes, inspect, sys, tkinter
        from random import Random
        sys.path.insert(0, {str(ROOT)!r})
        from gui.app import VoronoiApp
        from gui.controller import Action
        from tests.support.fixtures import OFFICIAL, general_points

        root = tkinter.Tk()
        app = VoronoiApp(root)
        app.controller.load_input(OFFICIAL / "vd_testdata.in")
        app.render(app.controller.set_points(general_points(Random(5), 900), "e2e"))
        state = {{}}

        def start():
            app.buttons[Action.RUN].invoke()
            state["generator"] = app.controller.generator
            root.after(400, send_close)

        def send_close():
            state["running"] = app.controller.running
            hwnd = ctypes.windll.user32.GetParent(root.winfo_id())
            ctypes.windll.user32.PostMessageW(hwnd, 0x0010, 0, 0)

        root.after(200, start)
        root.mainloop()
        print("running-at-close", state["running"])
        print("generator", inspect.getgeneratorstate(state["generator"]))
        print("cases", app.controller.cases)
    """), encoding="utf-8")
    done = subprocess.run(
        [sys.executable, "-X", "utf8", str(script)], capture_output=True, text=True,
        encoding="utf-8", timeout=120, cwd=ROOT,
    )
    assert done.returncode == 0, done.stderr
    assert done.stdout.split("\n")[:3] == ["running-at-close True", "generator GEN_CLOSED", "cases None"]


# ---------------------------------------------------------------- engine 切換（Phase 2D-3，P2-D3；Windows 驗證待執行）


def press_engine(app, key: str) -> None:
    """模擬滑鼠點擊 engine 分段按鈕。"""
    button = app.engine_buttons[key]
    assert button.state != "disabled", f"{button.text} 為停用狀態"
    width, height = button.size
    x, y = width // 2, height // 2
    button.event_generate("<Enter>", x=x, y=y)
    button.event_generate("<ButtonPress-1>", x=x, y=y)
    button.event_generate("<ButtonRelease-1>", x=x, y=y)
    button.event_generate("<Leave>", x=width + 5, y=y)
    app.root.update_idletasks()


def test_engine_switch_segmented_control(app):
    controller = app.controller
    assert controller.engine_key == "dcel" and app.engine_buttons["dcel"].selected
    assert app.engine_buttons["dcel"].text == "改良 (DCEL)"  # 分段按鈕顯示目前的 engine（F-W2 後無 engine 資訊列）
    assert polygon_fill(app.engine_buttons["dcel"]) == theme.SEGMENT_SELECTED["normal"][0]

    points = general_points(Random(2031), 40)
    set_points(app, points)
    press(app, Action.STEP)
    generator = controller.generator
    press_engine(app, "baseline")
    assert inspect.getgeneratorstate(generator) == inspect.GEN_CLOSED
    assert controller.engine_key == "baseline" and controller.points == list(points)
    assert app.engine_buttons["baseline"].selected and not app.engine_buttons["dcel"].selected
    assert app.engine_buttons["baseline"].text == "Baseline" and controller.mode is Mode.EDIT

    for key in ("baseline", "dcel"):
        if controller.engine_key != key:
            press_engine(app, key)
        press(app, Action.RUN)
        step_events(app, 30)
        assert controller.mode is Mode.DONE
        assert_final_diagram(app, points)


def test_engine_buttons_disabled_during_run(app):
    points = general_points(Random(1041), 700)
    set_points(app, points)
    press(app, Action.RUN)
    step_events(app, 0.2)
    assert app.controller.running, "Run 在第一批就結束，無法檢查執行中狀態"
    for button in app.engine_buttons.values():
        assert button.state == "disabled" and button.cget("cursor") == theme.CURSOR_DISABLED
    press(app, Action.CLEAR)
    pump(app.root)
    assert all(button.state != "disabled" for button in app.engine_buttons.values())
