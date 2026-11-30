# Copyright (c) 2026 NitanCos
# NSYSU Design and Analysis of Algorithms — Term Project: Voronoi Diagram (Divide-and-Conquer)

"""Tk view 的 smoke test：只在能建立 tkinter.Tk() 的顯示環境執行，否則 skip 並寫明原因。"""

import pytest

tkinter = pytest.importorskip("tkinter", reason="此 Python 沒有 tkinter")

from gui.controller import Action  # noqa: E402
from tests.gui.tk_support import create_root  # noqa: E402


@pytest.fixture
def app():
    root = create_root(tkinter)
    from gui.app import VoronoiApp

    application = VoronoiApp(root)
    root.update_idletasks()
    yield application
    application.close()


def test_canvas_is_exactly_600_without_border_or_highlight(app):
    canvas = app.canvas
    assert int(canvas.cget("width")) == 600 and int(canvas.cget("height")) == 600
    assert int(canvas.cget("highlightthickness")) == 0 and int(canvas.cget("borderwidth")) == 0
    assert canvas.winfo_reqwidth() == 600 and canvas.winfo_reqheight() == 600


def test_all_buttons_exist_with_spec_labels(app):
    expected = set(Action) - {Action.CANVAS_CLICK}
    assert set(app.buttons) == expected
    for action, button in app.buttons.items():
        assert button.text == action.value


def test_button_states_follow_controller(app):
    assert app.buttons[Action.STEP].state == "disabled"
    assert app.buttons[Action.NEXT_CASE].state == "disabled"
    app.render(app.controller.add_point(100, 100))
    assert app.buttons[Action.STEP].state == "normal"
    assert app.buttons[Action.STEP].cget("cursor") == "hand2"


def test_engine_segmented_buttons_default_to_dcel_and_follow_controller(app):
    from gui import theme
    from gui.controller import ENGINE_CHOICES

    assert [b.text for b in app.engine_buttons.values()] == [label for _, label, _ in ENGINE_CHOICES]
    assert app.engine_buttons["dcel"].selected and not app.engine_buttons["baseline"].selected
    assert app.engine_buttons["dcel"].palette is theme.SEGMENT_SELECTED
    assert "engine" not in app.info_values  # 分段按鈕顯示目前的 engine（F-W2 後無 engine 資訊列）
    app.engine_buttons["baseline"].invoke()
    assert app.controller.engine_key == "baseline"
    assert app.engine_buttons["baseline"].selected and not app.engine_buttons["dcel"].selected
    assert app.engine_buttons["baseline"].palette is theme.SEGMENT_SELECTED


def test_engine_buttons_are_disabled_while_running(app):
    from random import Random

    from tests.support.fixtures import general_points

    app.controller.clock = iter(range(0, 10**6)).__next__  # 每次呼叫前進 1 秒：第一批就交還控制權
    app.controller.set_points(general_points(Random(3), 200))
    view = app.controller.run_chunk()
    app.render(view)
    assert view.running
    assert all(button.state == "disabled" for button in app.engine_buttons.values())
    app.render(app.controller.clear())
    assert all(button.state != "disabled" for button in app.engine_buttons.values())
