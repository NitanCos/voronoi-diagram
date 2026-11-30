# Copyright (c) 2026 NitanCos
# NSYSU Design and Analysis of Algorithms — Term Project: Voronoi Diagram (Divide-and-Conquer)

"""Windows 原生 Tk 的 engine 切換端對端測試（Phase 2 Windows 驗證，smoke 清單第 25～32 項）。

- 只在 Windows 執行、標記 slow；fixture 與操作 helper 沿用 `test_app_e2e_windows.py`（只 import helper，不 import 測試函式）。
- 驅動真正的 `VoronoiApp`：分段按鈕與膠囊按鈕送出 `<Enter>`→`<ButtonPress-1>`→`<ButtonRelease-1>`，
  讀取 canvas item、按鈕狀態與資訊區比對。
- dcel／baseline 的比對一律是畫布上的實際 item（type、座標、顏色、線寬、dash），不經由 engine 回傳值。
- 回應性只記錄（`[e2e]` 前綴，以 `pytest -rP` 檢視），不設時間門檻（學生決定）。
"""

import inspect
import statistics
import sys
import time
from collections import Counter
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

from gui import theme  # noqa: E402
from gui.controller import ENGINE_CHOICES, Action, Mode  # noqa: E402
from tests.gui.test_app_e2e_windows import (  # noqa: E402,F401（app、dialogs 為 fixture）
    SAME_X, SCATTERED, app, as_counter, assert_final_diagram, button_parts, dash_text, dialogs, enabled_actions, info,
    items, lines, press, press_engine, pump, report, run_until_done, set_points, side_fits, step_events,
)
from tests.support.fixtures import OFFICIAL, general_points, official_groups  # noqa: E402
from voronoi.clip import drawing_segments  # noqa: E402
from voronoi.engines import baseline  # noqa: E402  hull／HP 是否應出現的期望值（P4-D1）

ENGINE_KEYS = [key for key, _, _ in ENGINE_CHOICES]
LABELS = {key: label for key, label, _ in ENGINE_CHOICES}
MODULES = {key: module for key, _, module in ENGINE_CHOICES}


def use_engine(app, key: str) -> None:
    if app.controller.engine_key != key:
        press_engine(app, key)
    assert app.controller.engine_key == key


def canvas_counter(app) -> Counter:
    """畫布全部 item 的多重集合（不依繪製順序；兩個 engine 的 edge 次序可以不同）。"""
    return Counter(tuple(sorted((k, v) for k, v in entry.items())) for entry in items(app.canvas))


def diagram_lines(app) -> list:
    return lines(items(app.canvas), theme.COLOR_DIAGRAM, theme.DIAGRAM_WIDTH)


def pause_snapshot(app) -> tuple:
    """Step 停點的完整畫面：畫布 item、資訊區、模式與狀態列。"""
    values = tuple((key, label.cget("text")) for key, label in app.info_values.items())
    return canvas_counter(app), values, app.controller.mode, app.status.cget("text")


def step_through(app) -> list[tuple]:
    """從編輯模式一路 Step 到建構完成，記錄每次按下後的畫面。"""
    snapshots = []
    while True:
        press(app, Action.STEP)
        snapshots.append(pause_snapshot(app))
        if app.controller.mode is Mode.DONE:
            return snapshots
        # P4-D1：每次 merge 三段，最多 3M+1 次。
        assert len(snapshots) <= 3 * len(app.controller.points) + 1, "Step 次數超過 3×merge 數＋1"


# ---------------------------------------------------------------- 第 25、28 項：預設、版面與外觀


def test_engine_row_layout_text_and_hover_states(app):
    controller = app.controller
    assert controller.engine_key == "dcel" == ENGINE_KEYS[0]
    assert app.engine_buttons["dcel"].selected and not app.engine_buttons["baseline"].selected
    assert [button.text for button in app.engine_buttons.values()] == [LABELS[key] for key in ENGINE_KEYS]
    assert "engine" not in app.info_values, "F-W2：分段按鈕已顯示目前的 engine，資訊區不另列"

    side = app.point_list.master.master
    label = app.engine_label
    assert label.cget("text") == theme.ENGINE_SECTION_LABEL
    assert label.winfo_reqwidth() <= label.winfo_width() + 1, "Engine 標籤被截斷"
    full_width = app.buttons[Action.LOAD_OUTPUT]
    font = app.font
    middle = label.winfo_y() + label.winfo_height() / 2
    right_edges = []
    for key, button in app.engine_buttons.items():
        width, height = button.size
        assert height == app.buttons[Action.LOAD_INPUT].size[1], "分段按鈕與一般按鈕高度不同"
        assert abs(button.winfo_y() + height / 2 - middle) <= 1, "Engine 標籤與分段按鈕不在同一列"
        assert button.winfo_x() >= label.winfo_x() + label.winfo_width()
        assert font.measure(button.text) <= width - height, f"{button.text} 文字超出膠囊直線段"
        right_edges.append(button.master.winfo_x() + button.winfo_x() + width)
        report(f"segment {key}", f"text {font.measure(button.text)}px / button {width}x{height}px at x={button.winfo_x()}")
    full_right = full_width.master.winfo_x() + full_width.winfo_x() + full_width.size[0]
    assert abs(max(right_edges) - full_right) <= 1, "分段按鈕右緣與下方按鈕不對齊"
    assert max(right_edges) <= side.winfo_width()

    # hover：底色加深＋1px 主色調描邊（D-19）；選中者沿用主色調的 hover。
    for key, button in app.engine_buttons.items():
        width, height = button.size
        assert button.state == "normal"
        button.event_generate("<Enter>", x=width // 2, y=height // 2)
        app.root.update_idletasks()
        body, outline, gloss = button_parts(button)
        fill, stroke, _ = button.palette["hover"]
        assert button.state == "hover" and button.itemcget(body, "fill").upper() == fill
        assert button.itemcget(outline, "outline").upper() == stroke.upper() and gloss
        if not button.selected:
            assert stroke == theme.BUTTON_ACCENT["normal"][0], "未選中的 hover 描邊應為主色調"
        assert fill != button.palette["normal"][0]
        button.event_generate("<Leave>", x=width + 5, y=height // 2)
        app.root.update_idletasks()
        assert button.state == "normal"

    # 150 點時點座標列表仍至少 5 行、側欄資訊不超出（F-W2 regression）。
    set_points(app, general_points(Random(7), 150), "測資第 20 組（已加點）")
    side_fits(app)
    line = font.metrics("linespace")
    report("點座標列表高度／可見行數", (app.point_list.winfo_height(), app.point_list.winfo_height() // line))


def test_engine_buttons_disabled_look_and_ignore_clicks_during_run(app):
    points = general_points(Random(153040064), 1500)
    set_points(app, points)
    press(app, Action.RUN)
    step_events(app, 0.1)
    controller = app.controller
    assert controller.running, "Run 在第一批就結束，無法檢查執行中狀態"
    generator = controller.generator
    for key, button in app.engine_buttons.items():
        body, _, gloss = button_parts(button)
        assert button.state == "disabled" and button.cget("cursor") == theme.CURSOR_DISABLED
        assert button.itemcget(body, "fill").upper() == button.palette["disabled"][0] and not gloss
        width, height = button.size
        for sequence in ("<Enter>", "<ButtonPress-1>", "<ButtonRelease-1>", "<Leave>"):
            button.event_generate(sequence, x=width // 2, y=height // 2)
        button.invoke()
        app.root.update_idletasks()
        assert button.state == "disabled"
        assert controller.engine_key == "dcel" and controller.generator is generator and controller.running
    run_until_done(app)
    assert controller.engine_key == "dcel"
    assert all(button.state == "normal" for button in app.engine_buttons.values())
    assert as_counter(diagram_lines(app)) == as_counter(
        (x1, y1, x2, y2) for (x1, y1), (x2, y2) in drawing_segments(MODULES["dcel"].construct(points).diagram.edges)
    )


# ---------------------------------------------------------------- 第 26 項：切換時保留點、測資檔與模式


def test_engine_switch_keeps_points_input_iterator_and_mode(app, dialogs):
    controller = app.controller
    groups = official_groups()
    dialogs.open_paths.append(OFFICIAL / "vd_testdata.in")
    press(app, Action.LOAD_INPUT)
    first = groups[0].points
    edit_canvas = canvas_counter(app)

    # 編輯模式：模式、點、來源、測資檔與畫面都不變。
    press_engine(app, "baseline")
    assert controller.engine_key == "baseline" and controller.mode is Mode.EDIT
    assert tuple(controller.points) == first and info(app, "source") == "測資第 1 組"
    assert Action.NEXT_CASE in enabled_actions(app) and canvas_counter(app) == edit_canvas

    # Step 中（第 1 組只有 2 點，停在唯一一次 merge 前）：generator 關閉、回到編輯模式、merge 進度歸零。
    press(app, Action.STEP)
    assert controller.mode is Mode.STEP
    generator = controller.generator
    assert inspect.getgeneratorstate(generator) == inspect.GEN_SUSPENDED
    press_engine(app, "dcel")
    assert inspect.getgeneratorstate(generator) == inspect.GEN_CLOSED
    assert controller.mode is Mode.EDIT and controller.generator is None
    assert tuple(controller.points) == first and info(app, "merge") == f"0 / {len(set(first)) - 1}"
    assert canvas_counter(app) == edit_canvas and "已停止目前的建構" in app.status.cget("text")

    # 建構完成：結果清除、回到編輯模式。
    press(app, Action.RUN)
    run_until_done(app)
    assert_final_diagram(app, first)
    press_engine(app, "baseline")
    assert controller.mode is Mode.EDIT and controller.result is None and canvas_counter(app) == edit_canvas
    assert Action.SAVE_OUTPUT in enabled_actions(app)
    press(app, Action.SAVE_OUTPUT)
    assert "尚未完成建構" in dialogs.messages[-1][2]

    # 測資檔 iterator 保留：下一組讀到第 2 組，engine 不變。
    press(app, Action.NEXT_CASE)
    assert info(app, "source") == "測資第 2 組" and tuple(controller.points) == groups[1].points
    assert controller.engine_key == "baseline"

    # 輸出檔模式：切換不影響顯示。
    for name in ("sample_a.txt", "sample_b.txt"):
        dialogs.open_paths.append(OFFICIAL / name)
        press(app, Action.LOAD_OUTPUT)
        shown, status, source = canvas_counter(app), app.status.cget("text"), info(app, "source")
        for key in ("dcel", "baseline"):
            press_engine(app, key)
            assert controller.mode is Mode.OUTPUT and canvas_counter(app) == shown
            assert info(app, "source") == source == f"輸出檔 {name}"
            assert {Action.STEP, Action.RUN}.isdisjoint(enabled_actions(app))
        report(f"輸出檔 {name} 切換前狀態列", status)
    click_point = (40, 50)
    app.canvas.event_generate("<Button-1>", x=click_point[0], y=click_point[1])
    app.root.update_idletasks()
    assert controller.mode is Mode.EDIT and controller.points == [click_point]
    assert [message for message in dialogs.messages if message[0] == "error"] == []


# ---------------------------------------------------------------- 第 29 項：官方 20 組，兩個 engine 的畫布相同


def test_official_groups_identical_canvas_on_both_engines(app, dialogs):
    groups = official_groups("vd_testdata.in")
    assert len(groups) == 20
    dialogs.open_paths.append(OFFICIAL / "vd_testdata.in")
    press(app, Action.LOAD_INPUT)
    summary = []
    for number, group in enumerate(groups, 1):
        assert info(app, "source") == f"測資第 {number} 組"
        drawn = {}
        for key in ("dcel", "baseline"):
            use_engine(app, key)
            press(app, Action.RUN)
            run_until_done(app)
            assert_final_diagram(app, group.points)
            exact = Counter(tuple(segment) for segment in diagram_lines(app))
            drawn[key] = (exact, canvas_counter(app))
        assert drawn["dcel"][0] == drawn["baseline"][0], f"第 {number} 組 edge 座標不同"
        assert drawn["dcel"][1] == drawn["baseline"][1], f"第 {number} 組畫布 item 不同"
        summary.append((number, len(group.points), sum(drawn["dcel"][0].values())))
        use_engine(app, "dcel")
        press(app, Action.NEXT_CASE)
    report("官方 20 組 (組, 點數, edge 數)", summary)
    assert dialogs.errors() == []


# ---------------------------------------------------------------- 第 30 項：Step 停點與上一次 HP 相同


STEP_CASES = {
    "scattered16": SCATTERED,
    "same_x": SAME_X,
    **{f"official_{fixture.case_id}": list(fixture.points) for fixture in official_groups("vd_testdata.in")},
}


@pytest.mark.parametrize("name", list(STEP_CASES))
def test_step_pauses_and_hp_identical_across_engines(app, name):
    points = STEP_CASES[name]
    runs = {}
    for key in ("dcel", "baseline"):
        use_engine(app, key)
        set_points(app, points, "e2e")
        runs[key] = step_through(app)
        assert_final_diagram(app, points)
    # P4-D1：每次 merge 三段 Step，完成需要 3M+1 次。
    assert len(runs["dcel"]) == len(runs["baseline"]) == 3 * (len(set(points)) - 1) + 1
    for index, (left, right) in enumerate(zip(runs["dcel"], runs["baseline"]), 1):
        assert left == right, f"第 {index} 次 Step 後的畫面不同"
    events = list(baseline.iter_construct(points))
    pairs = list(zip(events[::2], events[1::2]))
    hp_style = (theme.COLOR_HP.upper(), dash_text(theme.HP_DASH))

    def present(snapshot, style) -> bool:
        return any((dict(entry)["fill"], dict(entry)["dash"]) == style for entry in snapshot[0])

    def hull_style(color):
        return (color.upper(), dash_text(theme.HULL_DASH))

    for index, snapshot in enumerate(runs["dcel"][:-1]):
        before, after = pairs[index // 3]
        phase = index % 3  # 0＝A、1＝B、2＝C
        assert present(snapshot, hp_style) == (phase != 0), f"第 {index + 1} 次 Step 的 HP"
        sides = phase != 2
        assert present(snapshot, hull_style(theme.COLOR_HULL_LEFT)) == (sides and len(before.left.hull) >= 2)
        assert present(snapshot, hull_style(theme.COLOR_HULL_RIGHT)) == (sides and len(before.right.hull) >= 2)
        assert present(snapshot, hull_style(theme.COLOR_HULL_MERGED)) == (not sides and len(after.diagram.hull) >= 2)
    with_hp = sum(present(snapshot, hp_style) for snapshot in runs["dcel"])
    report(f"{name} Step 次數／顯示本次 HP 的停點數", (len(runs["dcel"]), with_hp))


# ---------------------------------------------------------------- 第 31 項：大量點時的回應性（只記錄）


@pytest.mark.parametrize(("key", "n"), [("dcel", 1500), ("dcel", 5000), ("baseline", 1500)])
def test_large_run_responsiveness_record_only(app, monkeypatch, key, n):
    """Run 期間的 10 ms UI 心跳間隔（中位數／最大）只記錄，不設門檻；斷言結果正確且 Run 期間不重畫畫布。"""
    use_engine(app, key)
    points = general_points(Random(153040064), n)
    set_points(app, points)
    draws = []
    original_draw = app._draw

    def counting_draw(drawing):
        draws.append(app.controller.running)
        original_draw(drawing)

    monkeypatch.setattr(app, "_draw", counting_draw)
    started = time.perf_counter()
    press(app, Action.RUN)
    durations, beats = run_until_done(app, timeout=600.0)
    elapsed = time.perf_counter() - started
    assert app.controller.merges_done == len(points) - 1
    assert draws == [False], "畫布只應在完成時重畫一次"
    expected = drawing_segments(MODULES[key].construct(points).diagram.edges)
    assert as_counter(diagram_lines(app)) == as_counter((x1, y1, x2, y2) for (x1, y1), (x2, y2) in expected)
    report(f"{key} {n} 點 Run 總時間 (s)", round(elapsed, 3))
    report(f"{key} {n} 點 dooneevent 次數", len(durations))
    report(f"{key} {n} 點 單一事件處理時間 中位數／最大 (s)",
           (round(statistics.median(durations), 4), round(max(durations), 4)))
    report(f"{key} {n} 點 心跳次數", len(beats))
    report(f"{key} {n} 點 心跳間隔 中位數／最大 (s)", (round(statistics.median(beats), 4), round(max(beats), 4)))
    pump(app.root)
