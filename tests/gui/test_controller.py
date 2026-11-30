# Copyright (c) 2026 NitanCos
# NSYSU Design and Analysis of Algorithms — Term Project: Voronoi Diagram (Divide-and-Conquer)

"""GUI controller 的 headless 測試（原規格第 6 節、4.3 Step／Run 語意）；不 import tkinter。"""

import ast
import inspect
from pathlib import Path

import pytest

from gui.controller import (
    Action,
    GuiController,
    Mode,
    Phase,
    Role,
    clamp_click,
    split_geometry,
)
from tests.support.fixtures import OFFICIAL, official_groups
from voronoi.clip import drawing_segments
from voronoi.engines import baseline
from voronoi.io_formats import STOP_MESSAGE, build_output, read_output
from voronoi.model import AfterMerge, BeforeMerge, SplitPosition, TopologyDiagnosticError

ROOT = Path(__file__).resolve().parents[2]
DIAMOND = [(193, 64), (193, 370), (103, 200), (283, 200)]
SCATTERED = [
    (60, 80), (150, 420), (210, 190), (90, 300), (260, 520), (300, 60), (330, 300), (380, 450),
    (420, 150), (470, 560), (520, 260), (560, 420), (130, 560), (240, 320), (480, 40), (570, 120),
]
# 根 merge 兩側相鄰點 x 相同（lexical 依 y 切分）。
SAME_X = [(300, 100), (300, 250), (300, 400), (300, 520), (150, 300), (450, 300)]


class FakeClock:
    """每次呼叫前進固定秒數，讓 run_chunk 的分批可重現。"""

    def __init__(self, tick: float = 0.01) -> None:
        self.now, self.tick = 0.0, tick

    def __call__(self) -> float:
        self.now += self.tick
        return self.now


def run_to_end(controller: GuiController, limit: int = 100000):
    views = [controller.run_chunk()]
    while views[-1].running:
        assert len(views) < limit
        views.append(controller.run_chunk())
    return views


def step_to_end(controller: GuiController):
    views = []
    while not views or views[-1].mode is not Mode.DONE:
        views.append(controller.step())
        assert views[-1].alert is None
    return views


def layer(view, role, kind="segments"):
    found = [item for item in getattr(view.drawing, kind) if item.role is role]
    assert len(found) <= 1
    return found[0] if found else None


# ---------------------------------------------------------------- 分層


@pytest.mark.parametrize("module", ["gui/controller.py", "gui/theme.py"])
def test_headless_modules_do_not_import_tkinter(module):
    tree = ast.parse((ROOT / module).read_text(encoding="utf-8"))
    names = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            names |= {alias.name.split(".")[0] for alias in node.names}
        elif isinstance(node, ast.ImportFrom) and node.module:
            names.add(node.module.split(".")[0])
    assert "tkinter" not in names


# ---------------------------------------------------------------- Step


def test_step_pauses_three_times_per_merge():
    """P4-D1：每次 merge 依序停在 A 合併前、B 畫出 HP、C 擦除後；A 不再顯示上一次 merge 的 HP。"""
    events = list(baseline.iter_construct(SCATTERED))
    befores = [event for event in events if isinstance(event, BeforeMerge)]
    controller = GuiController()
    controller.set_points(SCATTERED)
    views = step_to_end(controller)
    step_views = views[:-1]
    assert len(befores) == len(set(SCATTERED)) - 1
    assert len(step_views) == 3 * len(befores)
    for index, event in enumerate(befores):
        after = events[events.index(event) + 1]
        assert isinstance(after, AfterMerge)
        phase_a, phase_b, phase_c = step_views[3 * index:3 * index + 3]
        points = event.left.points
        used = set(event.left.site_ids) | set(event.right.site_ids)
        for view, phase in zip((phase_a, phase_b, phase_c), Phase):
            assert view.mode is Mode.STEP and not view.running
            assert view.info.phase_label == phase.value and view.info.merge_current == index + 1
            assert layer(view, Role.LEFT, "points").points == tuple(points[i] for i in event.left.site_ids)
            assert layer(view, Role.RIGHT, "points").points == tuple(points[i] for i in event.right.site_ids)
            assert layer(view, Role.OTHER, "points").points == tuple(
                p for i, p in enumerate(points) if i not in used
            )
            info = view.info
            done = index if phase is Phase.BEFORE else index + 1
            assert (info.merge_done, info.merge_total) == (done, len(befores))
            assert (info.depth, info.left_size, info.right_size) == (
                event.depth, len(event.left.site_ids), len(event.right.site_ids)
            )
        assert phase_a.status.endswith(f"第 {index + 1} 次 merge 前暫停")
        assert phase_b.status.endswith(f"第 {index + 1} 次 merge：畫出 HP (尚未擦除)")
        assert phase_c.status.endswith(f"第 {index + 1} 次 merge：擦除後")
        # A：左右子圖與分割線，沒有 HP。
        assert layer(phase_a, Role.LEFT).segments == drawing_segments(event.left.edges)
        assert layer(phase_a, Role.RIGHT).segments == drawing_segments(event.right.edges)
        assert layer(phase_a, Role.HP) is None
        assert phase_a.drawing.split == split_geometry(points, event.split)
        # B：左右子圖未擦除，疊上本次 HP。
        assert layer(phase_b, Role.LEFT) == layer(phase_a, Role.LEFT)
        assert layer(phase_b, Role.RIGHT) == layer(phase_a, Role.RIGHT)
        assert layer(phase_b, Role.HP).segments == drawing_segments(after.hp)
        assert phase_b.drawing.split == phase_a.drawing.split
        # C：本次 HP 仍標示；合併後不再畫分割線。
        assert layer(phase_c, Role.HP).segments == drawing_segments(after.hp)
        assert phase_c.drawing.split is None
    final = views[-1]
    expected = baseline.construct(SCATTERED).diagram
    assert final.drawing.split is None and final.drawing.outlines == ()
    assert layer(final, Role.DIAGRAM).segments == drawing_segments(expected.edges)
    assert final.info.merge_done == final.info.merge_total == len(befores)
    assert final.info.phase_label is None


def test_step_then_run_continues_same_generator():
    direct = GuiController()
    direct.set_points(SCATTERED)
    run_to_end(direct)

    controller = GuiController(clock=FakeClock())
    controller.set_points(SCATTERED)
    for _ in range(4):
        controller.step()
    generator = controller.generator
    assert inspect.getgeneratorstate(generator) == inspect.GEN_SUSPENDED
    first = controller.run_chunk()
    assert first.running and controller.generator is generator
    run_to_end(controller)
    assert controller.generator is generator
    assert inspect.getgeneratorstate(generator) == inspect.GEN_CLOSED
    assert controller.mode is Mode.DONE
    assert controller.result.diagram == direct.result.diagram == baseline.construct(SCATTERED).diagram


def test_draw_version_changes_only_when_drawing_content_changes(tmp_path):
    controller = GuiController(clock=FakeClock(0.01), run_budget=0.025)
    initial = controller.view()
    assert controller.view().draw_version == initial.draw_version
    added = controller.add_point(10, 10)
    assert added.draw_version > initial.draw_version
    controller.set_points(SCATTERED)
    edit = controller.view()
    # 只改狀態列（例如儲存被拒）不遞增。
    assert controller.save_output(tmp_path / "x.txt").draw_version == edit.draw_version
    paused = controller.step()
    assert paused.draw_version > edit.draw_version
    views = run_to_end(controller)
    running = [view for view in views if view.running]
    assert len(running) > 3
    # Run 期間畫面不變（沿用 Run 開始前的內容），版本不變；完成時才遞增一次。
    assert {view.draw_version for view in running} == {paused.draw_version}
    assert views[-1].draw_version == paused.draw_version + 1
    restarted = controller.run_chunk()
    assert restarted.running and restarted.draw_version == views[-1].draw_version + 1
    assert controller.clear().draw_version > restarted.draw_version


def test_run_chunk_advances_in_batches_without_partial_drawing():
    controller = GuiController(clock=FakeClock(0.01), run_budget=0.025)
    controller.set_points(SCATTERED)
    before = controller.step()
    views = run_to_end(controller)
    assert len(views) > 3
    running = views[:-1]
    assert all(view.running and view.mode is Mode.RUNNING for view in running)
    assert all(view.enabled == frozenset({Action.CLEAR}) for view in running)
    # 執行中沿用 Run 開始前的畫面，不畫部分結果。
    assert all(view.drawing is running[0].drawing for view in running)
    assert running[0].drawing == before.drawing
    progress = [view.info.merge_done for view in views]
    assert progress == sorted(progress) and progress[0] < progress[-2]
    assert views[-1].mode is Mode.DONE and not views[-1].running


def test_finished_construction_restarts_on_step_or_run():
    controller = GuiController()
    controller.set_points(DIAMOND)
    run_to_end(controller)
    old = controller.generator
    view = controller.step()
    assert view.status.startswith("重新開始")
    assert view.mode is Mode.STEP and view.info.merge_done == 0
    assert controller.generator is not old
    run_to_end(controller)
    view = controller.run_chunk()
    assert view.status.startswith("重新開始") and view.mode is Mode.DONE


# ---------------------------------------------------------------- 點選與 Clear


def test_click_is_clamped_to_canvas_integers():
    assert clamp_click(-5, 700.4) == (0, 600)
    assert clamp_click(10.6, 3.2) == (11, 3)
    controller = GuiController()
    controller.add_point(-1, 601)
    assert controller.points == [(0, 600)]


def test_add_point_and_clear_close_generator_and_reset():
    controller = GuiController()
    controller.set_points(DIAMOND)
    controller.step()
    generator = controller.generator
    view = controller.add_point(193, 64)
    assert inspect.getgeneratorstate(generator) == inspect.GEN_CLOSED
    assert controller.generator is None and controller.paused is None
    assert controller.merged is None and controller.phase is None
    assert view.mode is Mode.EDIT and view.info.merge_done == 0
    # 重複點允許加入，交給 engine 去重。
    assert view.info.points == (*DIAMOND, (193, 64)) and view.info.unique_count == 4
    controller.step()
    controller.step()
    generator = controller.generator
    view = controller.clear()
    assert inspect.getgeneratorstate(generator) == inspect.GEN_CLOSED
    assert controller.generator is None and controller.points == []
    assert view.mode is Mode.EDIT and view.drawing.points == () and Action.STEP not in view.enabled


def test_clear_aborts_running_construction():
    controller = GuiController(clock=FakeClock(0.01), run_budget=0.015)
    controller.set_points(SCATTERED)
    assert controller.run_chunk().running
    generator = controller.generator
    assert controller.add_point(10, 10).status == "Run 執行中，忽略畫布點選"
    view = controller.clear()
    assert inspect.getgeneratorstate(generator) == inspect.GEN_CLOSED
    assert not view.running and view.mode is Mode.EDIT and controller.result is None


# ---------------------------------------------------------------- 測資檔


def test_multi_case_file_reads_one_case_at_a_time_and_stops_at_zero():
    expected = [fixture.points for fixture in official_groups("vd_testdata.in")]
    controller = GuiController()
    view = controller.load_input(OFFICIAL / "vd_testdata.in")
    seen = []
    while view.alert is None:
        assert view.mode is Mode.EDIT and Action.NEXT_CASE in view.enabled
        assert view.info.source_label == f"測資第 {len(seen) + 1} 組"
        seen.append(view.info.points)
        assert layer(view, Role.SITE, "points").points == view.info.points
        if len(seen) % 2:
            run_to_end(controller)
        view = controller.next_case()
    assert seen == expected and len(seen) == 20
    # 讀到 0：規定訊息、停用下一組；尾端干擾資料不解析、不報錯。
    assert view.alert.kind == "info" and view.alert.text == STOP_MESSAGE == view.status
    assert Action.NEXT_CASE not in view.enabled and controller.cases is None


def test_clear_keeps_case_iterator():
    controller = GuiController()
    controller.load_input(OFFICIAL / "vd_testdata.in")
    controller.step()
    view = controller.clear()
    assert Action.NEXT_CASE in view.enabled
    view = controller.next_case()
    assert view.info.points == official_groups("vd_testdata.in")[1].points
    assert view.info.source_label == "測資第 2 組"


def test_file_without_zero_and_malformed_file(tmp_path):
    no_zero = tmp_path / "no_zero.in"
    no_zero.write_text("2\n1 1\n2 2\n", encoding="utf-8")
    controller = GuiController()
    assert controller.load_input(no_zero).info.points == ((1, 1), (2, 2))
    view = controller.next_case()
    assert view.alert.kind == "info" and Action.NEXT_CASE not in view.enabled

    broken = tmp_path / "broken.in"
    broken.write_text("2\n1 1\nabc\n", encoding="utf-8")
    view = controller.load_input(broken)
    assert view.alert.kind == "error" and "第 3 行" in view.alert.text
    assert controller.cases is None and Action.NEXT_CASE not in view.enabled


# ---------------------------------------------------------------- 輸出檔


class ForbiddenEngine:
    @staticmethod
    def iter_construct(points):
        raise AssertionError("載入輸出檔不得重新計算")


def test_save_and_load_output_round_trip(tmp_path):
    controller = GuiController()
    controller.set_points(DIAMOND)
    run_to_end(controller)
    path = tmp_path / "out.txt"
    view = controller.save_output(path)
    assert view.alert is None
    document = read_output(path)
    assert document == build_output(controller.result.diagram)

    viewer = GuiController(engine=ForbiddenEngine)
    view = viewer.load_output(path)
    assert view.mode is Mode.OUTPUT and view.alert is None
    assert layer(view, Role.SITE, "points").points == document.points
    assert layer(view, Role.DIAGRAM).segments == tuple(
        ((x1, y1), (x2, y2)) for x1, y1, x2, y2 in document.segments
    )
    assert view.info.points == document.points
    # 顯示模式只顯示、不重算。
    assert Action.STEP not in view.enabled and Action.RUN not in view.enabled
    assert viewer.step().mode is Mode.OUTPUT
    assert viewer.save_blocker() is not None
    # 新增點回到編輯模式，只有新點。
    view = viewer.add_point(5, 5)
    assert view.mode is Mode.EDIT and view.info.points == ((5, 5),)
    viewer.load_output(path)
    assert viewer.clear().mode is Mode.EDIT


def test_load_malformed_output_reports_error(tmp_path):
    path = tmp_path / "bad.txt"
    path.write_text("P 1 2\nX 3 4\n", encoding="utf-8")
    controller = GuiController()
    controller.set_points(DIAMOND)
    view = controller.load_output(path)
    assert view.alert.kind == "error" and "第 2 行" in view.alert.text
    assert view.mode is Mode.EDIT and controller.points == DIAMOND


# ---------------------------------------------------------------- 錯誤路徑


def test_save_before_construction_completes_is_refused(tmp_path):
    controller = GuiController()
    controller.set_points(DIAMOND)
    path = tmp_path / "out.txt"
    for _ in range(2):
        view = controller.save_output(path)
        assert view.alert.kind == "info" and "尚未完成建構" in view.alert.text
        assert not path.exists()
        controller.step()


@pytest.mark.parametrize("operation", ["step", "run_chunk"])
def test_input_domain_error_is_reported_without_drawing(operation):
    controller = GuiController()
    controller.set_points([(1.5, 2), (3, 4)])
    view = getattr(controller, operation)()
    assert view.alert.kind == "error" and view.alert.title == "輸入值域錯誤"
    assert "第 0 個輸入點" in view.alert.text
    assert view.mode is Mode.EDIT and controller.generator is None
    assert view.drawing.segments == () and view.drawing.split is None


class DiagnosticEngine:
    """第一個 BeforeMerge 之後拋出拓撲診斷的假 engine。"""

    @staticmethod
    def iter_construct(points):
        real = baseline.iter_construct(points)

        def generator():
            yield next(real)
            raise TopologyDiagnosticError("拓撲診斷（階段：HP 建構）：測試注入")

        return generator()


@pytest.mark.parametrize("operation", ["step", "run_chunk"])
def test_topology_diagnostic_stops_without_partial_result(operation):
    controller = GuiController(engine=DiagnosticEngine)
    controller.set_points(DIAMOND)
    if operation == "step":
        assert controller.step().mode is Mode.STEP
    view = getattr(controller, operation)()
    assert view.alert.kind == "error" and "測試注入" in view.alert.text
    assert view.mode is Mode.EDIT and not view.running and controller.result is None
    assert view.drawing.segments == () and view.drawing.split is None
    assert [item.role for item in view.drawing.points] == [Role.SITE]


# ---------------------------------------------------------------- 分割線


def test_split_geometry_for_distinct_and_equal_x():
    points = ((100.0, 200.0), (300.0, 50.0), (300.0, 100.0), (300.0, 400.0))
    distinct = split_geometry(points, SplitPosition(0, 1))
    assert (distinct.x, distinct.marker_y) == (200.0, None)
    same = split_geometry(points, SplitPosition(2, 3))
    assert (same.x, same.marker_y) == (300.0, 250.0)


def test_root_split_marker_when_same_x():
    controller = GuiController()
    controller.set_points(SAME_X)
    view = controller.step()
    while view.info.depth != 0:
        view = controller.step()
    assert view.drawing.split.x == 300 and view.drawing.split.marker_y == 325
    assert "依 y 切分" in view.info.split_text


# ---------------------------------------------------------------- engine 切換（Phase 2D-3，P2-D3）

import inspect as _inspect  # noqa: E402

from gui.controller import ENGINE_CHOICES  # noqa: E402
from voronoi.engines import dcel  # noqa: E402


def test_default_engine_is_dcel_and_info_shows_it():
    controller = GuiController()
    assert controller.engine is dcel and controller.engine_key == "dcel"
    view = controller.view()
    assert view.info.engine_label == "改良 (DCEL)" and view.engine_switchable
    assert [key for key, _, _ in ENGINE_CHOICES] == ["dcel", "baseline"]


def test_switching_engine_closes_generator_and_keeps_points():
    controller = GuiController()
    controller.set_points(SCATTERED)
    controller.step()
    generator = controller.generator
    view = controller.set_engine("baseline")
    assert _inspect.getgeneratorstate(generator) == _inspect.GEN_CLOSED
    assert controller.generator is None and controller.engine is baseline
    assert controller.points == SCATTERED and view.mode is Mode.EDIT
    assert view.info.engine_label == "Baseline" and "已切換為 Baseline" in view.status
    # 同一個 engine 再切一次不做事。
    again = controller.set_engine("baseline")
    assert "目前已使用" in again.status and controller.points == SCATTERED


def test_switching_engine_keeps_input_file_iterator(tmp_path):
    path = tmp_path / "cases.in"
    path.write_text("3\n100 100\n200 300\n300 100\n2\n50 50\n500 500\n0\n", encoding="utf-8")
    controller = GuiController()
    controller.load_input(path)
    cases = controller.cases
    controller.step()
    controller.set_engine("baseline")
    assert controller.cases is cases
    view = controller.next_case()
    assert view.info.points == ((50, 50), (500, 500)) and "第 2 組" in view.status


def test_switching_engine_does_not_change_output_display():
    controller = GuiController()
    controller.load_output(OFFICIAL / "sample_a.txt")
    before = controller.view()
    view = controller.set_engine("baseline")
    assert view.mode is Mode.OUTPUT and view.drawing == before.drawing
    assert view.draw_version == before.draw_version


def test_engine_switch_is_disabled_while_running():
    controller = GuiController(clock=FakeClock(0.01), run_budget=0.015)
    controller.set_points(SCATTERED)
    view = controller.run_chunk()
    assert view.running and not view.engine_switchable
    refused = controller.set_engine("baseline")
    assert controller.engine is dcel and refused.running and "無法切換" in refused.status


def test_unknown_engine_is_rejected():
    controller = GuiController()
    view = controller.set_engine("nope")
    assert view.alert is not None and controller.engine is dcel


@pytest.mark.parametrize("points", [SCATTERED, SAME_X, DIAMOND], ids=["scattered", "same-x", "diamond"])
def test_dcel_and_baseline_give_identical_step_and_run_views(points):
    results = {}
    for key, _, _ in ENGINE_CHOICES:
        stepper = GuiController()
        stepper.set_engine(key)
        stepper.set_points(points)
        step_views = step_to_end(stepper)
        runner = GuiController(clock=FakeClock())
        runner.set_engine(key)
        runner.set_points(points)
        run_views = run_to_end(runner)
        results[key] = (
            [(v.mode, v.drawing, v.info.merge_done, v.info.depth) for v in step_views],
            run_views[-1].drawing,
            stepper.result,
            runner.result,
        )
    assert results["dcel"] == results["baseline"]
