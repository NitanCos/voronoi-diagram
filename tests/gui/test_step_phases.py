# Copyright (c) 2026 NitanCos
# NSYSU Design and Analysis of Algorithms — Term Project: Voronoi Diagram (Divide-and-Conquer)

"""Phase 4（P4-D1）：Step 的三段暫停（A 合併前、B 畫出 HP、C 擦除後）與 convex hull 圖層；headless，不 import tkinter。

期望值一律由 engine 的事件（`iter_construct`）獨立推導，不使用 controller 的繪圖函式。
"""

import inspect
from collections import Counter
from random import Random

import pytest

from gui.controller import ENGINE_CHOICES, Action, GuiController, Mode, Phase, Role
from tests.support.fixtures import general_points, official_groups
from voronoi.clip import drawing_segments
from voronoi.engines import baseline, dcel
from voronoi.model import AfterMerge, BeforeMerge

ENGINES = [key for key, _, _ in ENGINE_CHOICES]
OFFICIAL_19 = list(official_groups()[18].points)
SAME_X = [(300, 100), (300, 250), (300, 400), (300, 520), (150, 300), (450, 300)]
CASES = {
    "official-19": OFFICIAL_19,
    "two-points": [(200, 300), (400, 300)],
    "collinear-3": [(100, 100), (200, 200), (300, 300)],
    "duplicates": [(50, 50), (50, 50), (300, 300), (300, 300), (450, 100)],
    "same-x": SAME_X,
    "single": [(300, 300), (300, 300)],
    "random-40": general_points(Random(4040), 40),
}


class FakeClock:
    def __init__(self, tick: float = 0.01) -> None:
        self.now, self.tick = 0.0, tick

    def __call__(self) -> float:
        self.now += self.tick
        return self.now


def make(key: str, points, **options) -> GuiController:
    controller = GuiController(**options)
    controller.set_engine(key)
    controller.set_points(points)
    return controller


def step_to_end(controller: GuiController):
    views = []
    while not views or views[-1].mode is not Mode.DONE:
        views.append(controller.step())
        assert views[-1].alert is None, views[-1].alert
        assert len(views) <= 3 * len(controller.points) + 1
    return views


def run_to_end(controller: GuiController):
    views = [controller.run_chunk()]
    while views[-1].running:
        views.append(controller.run_chunk())
    return views


def merges(key: str, points) -> list[tuple[BeforeMerge, AfterMerge]]:
    module = dict((k, m) for k, _, m in ENGINE_CHOICES)[key]
    events = list(module.iter_construct(points))
    pairs = list(zip(events[::2], events[1::2]))
    assert all(isinstance(b, BeforeMerge) and isinstance(a, AfterMerge) for b, a in pairs)
    return pairs


def layer(view, role, kind="segments"):
    found = [item for item in getattr(view.drawing, kind) if item.role is role]
    assert len(found) <= 1
    return found[0] if found else None


def expected_hull(diagram):
    """由 `VoronoiDiagram.hull` 直接取座標；回傳 (座標, 是否封閉) 或 None（少於 2 點）。"""
    coords = tuple(diagram.points[i] for i in diagram.hull)
    return None if len(coords) < 2 else (coords, len(coords) >= 3)


def outline(view, role):
    found = layer(view, role, "outlines")
    return None if found is None else (found.points, found.closed)


# ---------------------------------------------------------------- 序列與次數


@pytest.mark.parametrize("key", ENGINES)
@pytest.mark.parametrize("name", list(CASES))
def test_phase_sequence_is_abc_per_merge_then_done(name, key):
    points = CASES[name]
    total = len(set(points)) - 1
    views = step_to_end(make(key, points))
    assert len(views) == 3 * total + 1
    phases = [view.info.phase_label for view in views[:-1]]
    assert phases == [phase.value for phase in Phase] * total
    assert all(view.mode is Mode.STEP for view in views[:-1])
    assert views[-1].mode is Mode.DONE and views[-1].info.phase_label is None
    assert [view.info.merge_current for view in views[:-1]] == [k for k in range(1, total + 1) for _ in range(3)]


# ---------------------------------------------------------------- 每一段的內容


@pytest.mark.parametrize("key", ENGINES)
@pytest.mark.parametrize("name", list(CASES))
def test_hulls_and_hp_at_every_pause_come_from_the_events(name, key):
    points = CASES[name]
    pairs = merges(key, points)
    views = step_to_end(make(key, points))[:-1]
    assert len(views) == 3 * len(pairs)
    for index, (before, after) in enumerate(pairs):
        phase_a, phase_b, phase_c = views[3 * index:3 * index + 3]
        for view in (phase_a, phase_b):
            assert outline(view, Role.HULL_LEFT) == expected_hull(before.left)
            assert outline(view, Role.HULL_RIGHT) == expected_hull(before.right)
            assert outline(view, Role.HULL_MERGED) is None and not view.drawing.outlines_on_top
        assert outline(phase_c, Role.HULL_MERGED) == expected_hull(after.diagram)
        assert outline(phase_c, Role.HULL_LEFT) is None and outline(phase_c, Role.HULL_RIGHT) is None
        assert phase_c.drawing.outlines_on_top
        # A 沒有 HP；B 的左右子圖與 A 相同（未擦除），HP 為本次 AfterMerge.hp；C 仍標示本次 HP。
        assert layer(phase_a, Role.HP) is None
        assert layer(phase_a, Role.LEFT).segments == drawing_segments(before.left.edges)
        assert layer(phase_a, Role.RIGHT).segments == drawing_segments(before.right.edges)
        assert layer(phase_b, Role.LEFT) == layer(phase_a, Role.LEFT)
        assert layer(phase_b, Role.RIGHT) == layer(phase_a, Role.RIGHT)
        hp = drawing_segments(after.hp)
        assert hp, "端點都在畫布內的兩組 site 之間的 HP 一定穿過畫布"
        assert layer(phase_b, Role.HP).segments == hp
        assert layer(phase_c, Role.HP).segments == hp


PARTITION_CASES = {"official-19": OFFICIAL_19, "random-60": general_points(Random(6060), 60),
                   "random-25": general_points(Random(2525), 25)}


@pytest.mark.parametrize("key", ENGINES)
@pytest.mark.parametrize("name", list(PARTITION_CASES))
def test_phase_c_segments_partition_the_merged_diagram(name, key):
    """Phase C：LEFT、RIGHT、HP 三組線段的聯集等於 drawing_segments(diagram.edges)，且兩兩不重疊。"""
    points = PARTITION_CASES[name]
    pairs = merges(key, points)
    views = step_to_end(make(key, points))[:-1]
    for index, (before, after) in enumerate(pairs):
        phase_c = views[3 * index + 2]
        groups = [Counter(layer(phase_c, role).segments) for role in (Role.LEFT, Role.RIGHT, Role.HP)]
        assert sum(groups, Counter()) == Counter(drawing_segments(after.diagram.edges))
        for i in range(3):
            for j in range(i + 1, 3):
                assert not (set(groups[i]) & set(groups[j])), (index, i, j)
        left = set(before.left.site_ids)
        expected_left = drawing_segments(tuple(e for e in after.diagram.edges if {e.site_a, e.site_b} <= left))
        assert Counter(layer(phase_c, Role.LEFT).segments) == Counter(expected_left)


@pytest.mark.parametrize("name", ["official-19", "same-x", "random-40", "collinear-3"])
def test_dcel_and_baseline_drawings_are_equal_at_every_pause(name):
    drawings = {key: [(v.mode, v.drawing, v.info) for v in step_to_end(make(key, CASES[name]))] for key in ENGINES}
    assert len(drawings["dcel"]) == len(drawings["baseline"])
    for index, (left, right) in enumerate(zip(drawings["dcel"], drawings["baseline"])):
        assert left[:2] == right[:2], f"第 {index + 1} 次 Step 的畫面不同"
        assert left[2].merge_current == right[2].merge_current and left[2].phase_label == right[2].phase_label


def test_collinear_hull_is_a_segment_and_single_point_has_no_hull():
    controller = make("dcel", CASES["collinear-3"])
    # 第 1 次 merge 是右半 {(200,200)}＋{(300,300)}：兩側各 1 點，都不畫 hull。
    view = controller.step()
    assert view.drawing.outlines == ()
    for _ in range(3):
        view = controller.step()
    # 根 merge 的 Phase A：左 {(100,100)} 只有 1 點不畫；右 {(200,200),(300,300)} 的 hull 為線段。
    assert view.info.phase_label == Phase.BEFORE.value and view.info.depth == 0
    assert outline(view, Role.HULL_LEFT) is None
    assert outline(view, Role.HULL_RIGHT) == (((200, 200), (300, 300)), False)
    for _ in range(2):
        view = controller.step()
    assert view.info.phase_label == Phase.AFTER.value
    assert outline(view, Role.HULL_MERGED) == (((100, 100), (300, 300)), False)


# ---------------------------------------------------------------- Run 延續與重置


def step_into(controller: GuiController, phase: Phase, merge: int = 2) -> None:
    for _ in range(3 * (merge - 1) + list(Phase).index(phase) + 1):
        controller.step()
    assert controller.phase is phase and controller.mode is Mode.STEP


@pytest.mark.parametrize("phase", [Phase.HP, Phase.AFTER])
@pytest.mark.parametrize("key", ENGINES)
def test_run_from_phase_b_or_c_continues_the_same_generator(key, phase):
    direct = make(key, OFFICIAL_19, clock=FakeClock())
    run_to_end(direct)
    controller = make(key, OFFICIAL_19, clock=FakeClock())
    step_into(controller, phase)
    generator = controller.generator
    first = controller.run_chunk()
    assert first.running and controller.generator is generator
    assert first.enabled == frozenset({Action.CLEAR})
    views = run_to_end(controller)
    assert controller.generator is generator and inspect.getgeneratorstate(generator) == inspect.GEN_CLOSED
    assert views[-1].mode is Mode.DONE and controller.phase is None and controller.merged is None
    assert controller.result.diagram == direct.result.diagram
    assert views[-1].drawing == direct.view().drawing


@pytest.mark.parametrize("phase", [Phase.HP, Phase.AFTER])
@pytest.mark.parametrize("operation", ["switch-engine", "clear", "add-point", "set-points"])
def test_reset_from_phase_b_or_c_closes_generator_and_returns_to_edit(phase, operation):
    controller = make("dcel", OFFICIAL_19)
    step_into(controller, phase)
    generator = controller.generator
    view = {
        "switch-engine": lambda: controller.set_engine("baseline"),
        "clear": controller.clear,
        "add-point": lambda: controller.add_point(10, 10),
        "set-points": lambda: controller.set_points(SAME_X),
    }[operation]()
    assert inspect.getgeneratorstate(generator) == inspect.GEN_CLOSED
    assert controller.generator is None and controller.paused is None
    assert controller.merged is None and controller.phase is None
    assert view.mode is Mode.EDIT and view.info.merge_done == 0 and view.info.phase_label is None
    assert view.drawing.outlines == () and layer(view, Role.HP) is None


# ---------------------------------------------------------------- 事件順序防呆


class _FakeEngine:
    """BeforeMerge 之後不是 AfterMerge 的假 engine（`then` 為之後的行為）。"""

    __name__ = "fake"

    def __init__(self, then: str) -> None:
        self.then = then
        self.generators = []

    def iter_construct(self, points):
        first = next(event for event in baseline.iter_construct(points) if isinstance(event, BeforeMerge))

        def generate():
            yield first
            if self.then == "before-again":
                yield first
            return None

        generator = generate()
        self.generators.append(generator)
        return generator


@pytest.mark.parametrize("then", ["before-again", "stop"])
def test_wrong_event_after_phase_a_fails_without_entering_a_wrong_phase(then):
    engine = _FakeEngine(then)
    controller = GuiController(engine=engine)
    controller.set_points(OFFICIAL_19)
    assert controller.step().info.phase_label == Phase.BEFORE.value
    view = controller.step()
    assert view.alert is not None and view.alert.kind == "error" and view.alert.title == "engine 事件順序錯誤"
    assert "AfterMerge" in view.alert.text
    assert view.mode is Mode.EDIT and controller.phase is None and controller.merged is None
    assert controller.generator is None
    assert inspect.getgeneratorstate(engine.generators[-1]) == inspect.GEN_CLOSED
    assert [layer.role for layer in view.drawing.points] == [Role.SITE]
    assert view.drawing.segments == () and view.drawing.outlines == ()
