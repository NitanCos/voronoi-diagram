# Copyright (c) 2026 NitanCos
# NSYSU Design and Analysis of Algorithms — Term Project: Voronoi Diagram (Divide-and-Conquer)

"""GUI 狀態與操作（原規格第 6 節、4.3 Step／Run 語意）；不 import tkinter，可 headless 測試。

每個操作回傳不可變的 `View`，描述「要繪製的內容」：點與線段只標示角色（Role），
顏色由 view 層（`gui/theme.py`）決定。繪圖內容（點、線、分割線）改變時 `draw_version` 遞增，
view 只在版本改變時重畫畫布（Run 期間畫面不變，不重畫）。

- Step（P4-D1）：每次 merge 分三段暫停。A「合併前」：generator 停在 BeforeMerge，顯示左右子圖與左右 convex hull；
  B「畫出 HP」：再推進一個事件（必須是同一次 merge 的 AfterMerge，否則以錯誤結束），左右子圖未擦除並疊上本次 HP；
  C「擦除後」：不推進 generator，只改畫合併後的 VD（依左右著色，跨左右的 edge 即 HP）與合併後的 hull。
  C 再按 Step 才推進到下一個 BeforeMerge；generator 結束即顯示最終結果。完成需要 3M+1 次 Step（M＝不重複點數−1）。
  hull 一律取自 `VoronoiDiagram.hull`，不在 GUI 重新計算。
- Run：延續同一個 generator（不重新建構），`run_chunk` 每批至少一個事件、累積約 25 ms
  後交還控制權；時間只在事件之間檢查，單一 merge 無法中途打斷（baseline 為 O(n²)）。
  執行中只顯示 Run 開始前的畫面與進度，不畫部分結果；只有 Clear 可用。
- 新增點、Clear、載入新資料時先 `generator.close()` 再重置。Clear 保留測資檔 iterator；
  測資檔只在重新載入、讀到 0 或 EOF、讀取錯誤及關閉視窗時關閉（學生決定）。
- 建構完成後再按 Step／Run，以同一組點建立新 generator 從頭開始（學生決定）。
- 錯誤（值域、拓撲診斷、檔案格式／讀寫）以 Alert 回報並回到編輯模式，不保留部分結果。
- engine 切換（P2-D3，規格 §12.3）：預設為改良版 dcel；`set_engine` 先 close generator 再重置建構狀態，
  保留點與測資檔 iterator；顯示輸出檔時不影響顯示；Run 執行中不可切換（`View.engine_switchable` 為 False）。
  Step 中或建構完成時切換會回到編輯模式，因為暫停點與結果屬於舊 engine 的 generator。
"""

import time
from collections.abc import Callable, Iterator, Sequence
from dataclasses import dataclass
from enum import Enum
from pathlib import Path
from typing import Literal

from voronoi.clip import FloatSegment, drawing_segments
from voronoi.engines import baseline, dcel
from voronoi.io_formats import (
    STOP_MESSAGE,
    FormatError,
    InputCase,
    InputStop,
    OutputDocument,
    read_input,
    read_output,
    write_output,
)
from voronoi.model import (
    AfterMerge,
    BeforeMerge,
    Construction,
    InputDomainError,
    Point,
    SplitPosition,
    TopologyDiagnosticError,
    VoronoiResult,
)

CANVAS_LIMIT = 600
RUN_BUDGET_SECONDS = 0.025
ALERT_TEXT_LIMIT = 2000


class Mode(Enum):
    EDIT = "編輯"
    STEP = "Step by step"
    RUNNING = "Run (執行中)"
    DONE = "完成"
    OUTPUT = "顯示輸出檔"


class Phase(Enum):
    """Step 暫停在一次 merge 的哪一段（P4-D1）。"""

    BEFORE = "合併前"
    HP = "畫出 HP"
    AFTER = "擦除後"


class Role(Enum):
    LEFT = "S_L"          # 顏色 A
    RIGHT = "S_R"         # 顏色 B
    OTHER = "其他點"       # 灰色
    HP = "本次 HP"         # 顏色 C
    SITE = "點"
    DIAGRAM = "VD"
    HULL_LEFT = "S_L hull"
    HULL_RIGHT = "S_R hull"
    HULL_MERGED = "合併後 hull"


class Action(Enum):
    LOAD_INPUT = "載入測資檔"
    NEXT_CASE = "下一組"
    STEP = "Step by step"
    RUN = "Run"
    CLEAR = "Clear"
    SAVE_OUTPUT = "儲存輸出檔"
    LOAD_OUTPUT = "載入輸出檔（顯示）"
    CANVAS_CLICK = "畫布點選"


# engine 切換選項（P2-D3）：(key, 側欄顯示名稱, engine 模組)；第一個是預設。
ENGINE_CHOICES = (
    ("dcel", "改良 (DCEL)", dcel),
    ("baseline", "Baseline", baseline),
)
DEFAULT_ENGINE = ENGINE_CHOICES[0][2]


@dataclass(frozen=True, slots=True)
class PointLayer:
    role: Role
    points: tuple[Point, ...]


@dataclass(frozen=True, slots=True)
class SegmentLayer:
    """已截斷到畫布、未取整的線段（`drawing_segments`）；不做 D-11 合併。"""

    role: Role
    segments: tuple[FloatSegment, ...]


@dataclass(frozen=True, slots=True)
class OutlineLayer:
    """convex hull 的頂點（`VoronoiDiagram.hull` 的順序）；closed 時首尾相接（≥3 點），否則為線段（2 點）。"""

    role: Role
    points: tuple[Point, ...]
    closed: bool


@dataclass(frozen=True, slots=True)
class SplitLine:
    """分割線 L：垂直線 x；兩點 x 相同時 marker_y 為兩點 y 中點（依 y 切分的位置）。"""

    x: float
    marker_y: float | None


@dataclass(frozen=True, slots=True)
class Info:
    mode_label: str
    engine_label: str
    source_label: str
    points: tuple[Point, ...]
    unique_count: int
    merge_done: int
    merge_total: int
    depth: int | None
    left_size: int | None
    right_size: int | None
    split_text: str | None
    phase_label: str | None = None    # Step 暫停時的段落（P4-D1）
    merge_current: int | None = None  # Step 暫停時正在進行第幾次 merge（1 起算）


@dataclass(frozen=True, slots=True)
class Alert:
    kind: Literal["error", "info"]
    title: str
    text: str


@dataclass(frozen=True, slots=True)
class Drawing:
    """畫布內容；Run 期間重複使用同一個物件，view 可據此略過重繪。

    疊放順序：線段（HP 除外）→ hull → 分割線 → HP → 點；`outlines_on_top` 時為線段 → HP → hull → 點（Phase C）。
    """

    points: tuple[PointLayer, ...]
    segments: tuple[SegmentLayer, ...]
    split: SplitLine | None
    outlines: tuple[OutlineLayer, ...] = ()
    outlines_on_top: bool = False


@dataclass(frozen=True, slots=True)
class View:
    mode: Mode
    drawing: Drawing
    info: Info
    status: str
    alert: Alert | None
    enabled: frozenset[Action]
    running: bool
    draw_version: int
    engine_switchable: bool = True


EMPTY_DRAWING = Drawing((), (), None)


def clamp_click(x: float, y: float) -> tuple[int, int]:
    """滑鼠座標轉整數並 clamp 到 [0,600]（畫布像素即資料座標）。"""
    return tuple(min(max(int(round(value)), 0), CANVAS_LIMIT) for value in (x, y))


def split_geometry(points: Sequence[Point], split: SplitPosition) -> SplitLine:
    """由 SplitPosition 兩點決定分割線；x 相同（lexical 依 y 切分）時加 y 中點標記。"""
    (x1, y1), (x2, y2) = points[split.left_site], points[split.right_site]
    if x1 != x2:
        return SplitLine((x1 + x2) / 2, None)
    return SplitLine(x1, (y1 + y2) / 2)


def split_description(points: Sequence[Point], split: SplitPosition) -> str:
    (x1, y1), (x2, y2) = points[split.left_site], points[split.right_site]
    if x1 != x2:
        return f"x = {(x1 + x2) / 2:g} (S_L 在左、S_R 在右)"
    return (
        f"x = {x1:g} 上依 y 切分於 y = {(y1 + y2) / 2:g}："
        f"x < {x1:g} 或 (x = {x1:g}, y ≤ {y1:g}) 屬 S_L"
    )


def hull_outline(role: Role, diagram) -> OutlineLayer | None:
    """`VoronoiDiagram.hull`（全域 site index）轉為座標；只有 1 點時不畫（點本身已顯示）。"""
    hull = tuple(diagram.points[i] for i in diagram.hull)
    if len(hull) < 2:
        return None
    return OutlineLayer(role, hull, len(hull) >= 3)


def _truncate(text: str) -> str:
    return text if len(text) <= ALERT_TEXT_LIMIT else text[:ALERT_TEXT_LIMIT] + "\n…（訊息過長已截斷）"


class GuiController:
    """GUI 狀態機；engine 需符合 `voronoi.model.Engine`（預設 dcel，P2-D3），clock 供測試注入。"""

    def __init__(self, engine=DEFAULT_ENGINE, clock: Callable[[], float] = time.perf_counter,
                 run_budget: float = RUN_BUDGET_SECONDS) -> None:
        self.engine = engine
        self.clock = clock
        self.run_budget = run_budget
        self.points: list[Point] = []
        self.source = "滑鼠輸入"
        self.cases: Iterator[InputCase | InputStop] | None = None
        self.case_number = 0
        self.generator: Construction | None = None
        self.paused: BeforeMerge | None = None
        self.merged: AfterMerge | None = None  # Phase B、C：目前這次 merge 的 AfterMerge
        self.phase: Phase | None = None
        self.merges_done = 0
        self.result: VoronoiResult | None = None
        self.output: OutputDocument | None = None
        self.output_name = ""
        self.mode = Mode.EDIT
        self._run_drawing: Drawing | None = None
        self._run_prefix = ""
        self._last_drawing: Drawing | None = None
        self._draw_version = 0

    # ------------------------------------------------------------------ 狀態查詢

    @property
    def running(self) -> bool:
        return self.mode is Mode.RUNNING

    @property
    def engine_key(self) -> str | None:
        return next((key for key, _, module in ENGINE_CHOICES if module is self.engine), None)

    @property
    def engine_label(self) -> str:
        return next((label for _, label, module in ENGINE_CHOICES if module is self.engine),
                    getattr(self.engine, "__name__", "自訂 engine"))

    def merge_total(self) -> int:
        return max(len(set(self.points)) - 1, 0)

    def enabled(self) -> frozenset[Action]:
        if self.running:
            return frozenset({Action.CLEAR})
        actions = {Action.LOAD_INPUT, Action.CLEAR, Action.SAVE_OUTPUT, Action.LOAD_OUTPUT, Action.CANVAS_CLICK}
        if self.cases is not None:
            actions.add(Action.NEXT_CASE)
        if self.mode is not Mode.OUTPUT and self.points:
            actions |= {Action.STEP, Action.RUN}
        return frozenset(actions)

    def save_blocker(self) -> str | None:
        """不能儲存時回傳提示（尚未完成建構）；可儲存時為 None。"""
        if self.mode is Mode.OUTPUT:
            return "目前顯示的是載入的輸出檔，不是建構結果；請先 Step 或 Run 到結束再儲存。"
        if self.mode is not Mode.DONE or self.result is None:
            return "尚未完成建構：請先以 Step 或 Run 執行到結束，再儲存輸出檔。"
        return None

    # ------------------------------------------------------------------ 輸入點

    def add_point(self, x: float, y: float) -> View:
        if self.running:
            return self._view("Run 執行中，忽略畫布點選")
        point = clamp_click(x, y)
        self._reset_construction()
        if self.mode is Mode.OUTPUT:
            self.output, self.points, self.source = None, [], "滑鼠輸入"
        elif self.source.startswith("測資") and not self.source.endswith("（已加點）"):
            self.source += "（已加點）"
        self.points.append(point)
        self.mode = Mode.EDIT
        return self._view(f"新增點 {point}")

    def set_points(self, points: Sequence[Point], source: str = "程式輸入") -> View:
        self._reset_construction()
        self.points, self.source, self.output, self.mode = list(points), source, None, Mode.EDIT
        return self._view(f"設定 {len(self.points)} 個點")

    def clear(self) -> View:
        """清除點、generator 與顯示中的輸出檔；保留測資檔 iterator（學生決定）。"""
        was_running = self.running
        self._reset_construction()
        self.points, self.source, self.output, self.mode = [], "滑鼠輸入", None, Mode.EDIT
        return self._view("已中止 Run 並清除" if was_running else "已清除")

    # ------------------------------------------------------------------ engine 切換

    def set_engine(self, key: str) -> View:
        """切換 engine（P2-D3）：close generator、重置建構狀態，保留點、測資檔 iterator 與輸出檔顯示。"""
        if self.running:
            return self._view("Run 執行中，無法切換 engine")
        choice = next((item for item in ENGINE_CHOICES if item[0] == key), None)
        if choice is None:
            return self._view("未知的 engine", Alert("error", "切換 engine", f"未知的 engine：{key!r}"))
        _, label, module = choice
        if module is self.engine:
            return self._view(f"目前已使用 {label}")
        had_construction = self.generator is not None or self.result is not None
        self._reset_construction()
        self.engine = module
        if self.mode is not Mode.OUTPUT:
            self.mode = Mode.EDIT
        suffix = "；已停止目前的建構，點保留" if had_construction else ""
        return self._view(f"已切換為 {label}{suffix}")

    # ------------------------------------------------------------------ 測資檔

    def load_input(self, path: str | Path) -> View:
        if self.running:
            return self._view("Run 執行中，請先 Clear")
        self._close_cases()
        self.cases, self.case_number = read_input(path), 0
        return self.next_case()

    def next_case(self) -> View:
        if self.running:
            return self._view("Run 執行中，請先 Clear")
        if self.cases is None:
            return self._view("沒有開啟中的測資檔", Alert("info", "下一組", "請先載入測資檔。"))
        try:
            item = next(self.cases)
        except StopIteration:
            self._close_cases()
            text = "測資檔已結束（未讀到點數為零的結尾）"
            return self._view(text, Alert("info", "下一組", text))
        except (FormatError, OSError) as error:
            self._close_cases()
            return self._view("測資檔讀取失敗", Alert("error", "測資檔格式錯誤", _truncate(str(error))))
        if isinstance(item, InputStop):
            self._close_cases()
            return self._view(item.message, Alert("info", "下一組", item.message))
        self.case_number += 1
        self._reset_construction()
        self.points, self.output, self.mode = list(item.points), None, Mode.EDIT
        self.source = f"測資第 {self.case_number} 組"
        return self._view(f"讀入第 {self.case_number} 組：{item.count} 點")

    # ------------------------------------------------------------------ Step／Run

    def step(self) -> View:
        if Action.STEP not in self.enabled():
            return self._view("目前無法 Step")
        if self.mode is Mode.STEP and self.phase is Phase.BEFORE:
            return self._step_to_hp()
        if self.mode is Mode.STEP and self.phase is Phase.HP:
            self.phase = Phase.AFTER  # 不推進 generator，只換成擦除後的畫面
            return self._view(f"Step：第 {self.merges_done} 次 merge：擦除後")
        prefix = self._prepare()
        if isinstance(prefix, View):
            return prefix
        try:
            while True:
                event = next(self.generator)
                if self._record(event):
                    self.mode = Mode.STEP
                    return self._view(f"{prefix}Step：第 {self.merges_done + 1} 次 merge 前暫停")
        except StopIteration as stop:
            return self._finish(stop.value, prefix)
        except TopologyDiagnosticError as error:
            return self._fail(error, "拓撲診斷錯誤")

    def _step_to_hp(self) -> View:
        """Phase A → B：推進一個事件，必須是同一次 merge 的 AfterMerge；否則以錯誤結束，不進入錯誤的 phase。"""
        try:
            event = next(self.generator)
        except StopIteration:
            event = None
        except TopologyDiagnosticError as error:
            return self._fail(error, "拓撲診斷錯誤")
        if not isinstance(event, AfterMerge):
            found = "generator 已結束" if event is None else type(event).__name__
            error = RuntimeError(f"BeforeMerge 之後應為同一次 merge 的 AfterMerge，實際為 {found}")
            return self._fail(error, "engine 事件順序錯誤")
        self._record(event)
        self.phase = Phase.HP
        return self._view(f"Step：第 {self.merges_done} 次 merge：畫出 HP (尚未擦除)")

    def run_chunk(self) -> View:
        """開始或延續 Run：推進至少一個事件，累積達 run_budget 秒後交還控制權。"""
        if not self.running:
            if Action.RUN not in self.enabled():
                return self._view("目前無法 Run")
            prefix = self._prepare()
            if isinstance(prefix, View):
                return prefix
            self._run_drawing = self._drawing()
            self._run_prefix = prefix
            self.mode = Mode.RUNNING
        start = self.clock()
        try:
            while True:
                self._record(next(self.generator))
                if self.clock() - start >= self.run_budget:
                    return self._view(f"{self._run_prefix}Run 執行中…")
        except StopIteration as stop:
            return self._finish(stop.value, self._run_prefix)
        except TopologyDiagnosticError as error:
            return self._fail(error, "拓撲診斷錯誤")

    def _prepare(self) -> str | View:
        """確保有可推進的 generator；建構完成後則以同一組點重新開始。回傳狀態前綴或錯誤 View。"""
        prefix = ""
        if self.mode is Mode.DONE:
            self._reset_construction()
            prefix = "重新開始；"
        if self.generator is None:
            try:
                self.generator = self.engine.iter_construct(self.points)
            except InputDomainError as error:
                return self._fail(error, "輸入值域錯誤")
        return prefix

    def _record(self, event) -> bool:
        """記錄事件；BeforeMerge 回傳 True（Step 的 Phase A 停點）。"""
        if isinstance(event, AfterMerge):
            self.merged = event
            self.merges_done += 1
            return False
        if isinstance(event, BeforeMerge):
            self.paused, self.merged, self.phase = event, None, Phase.BEFORE
            return True
        raise TypeError(f"未知的 engine 事件：{event!r}")

    def _finish(self, result: VoronoiResult, prefix: str) -> View:
        self.result, self.paused, self.mode, self._run_drawing = result, None, Mode.DONE, None
        self.merged, self.phase = None, None
        return self._view(f"{prefix}建構完成：{len(result.diagram.site_ids)} 個不重複點、"
                          f"{len(result.diagram.edges)} 條 edge")

    def _fail(self, error: Exception, title: str) -> View:
        self._reset_construction()
        self.mode = Mode.EDIT
        return self._view(f"{title}，已停止建構（不顯示部分結果）", Alert("error", title, _truncate(str(error))))

    def abort(self, reason: str) -> View:
        """view 層遇到未預期例外時呼叫：停止建構、保留點，回到編輯模式。"""
        self._reset_construction()
        if self.mode is not Mode.OUTPUT:
            self.mode = Mode.EDIT
        return self._view(reason, Alert("error", "未預期的錯誤", _truncate(reason)))

    # ------------------------------------------------------------------ 輸出檔

    def save_output(self, path: str | Path) -> View:
        blocker = self.save_blocker()
        if blocker is not None:
            return self._view(blocker, Alert("info", "無法儲存", blocker))
        try:
            write_output(path, self.result.diagram)
        except OSError as error:
            return self._view("儲存失敗", Alert("error", "儲存輸出檔失敗", _truncate(str(error))))
        return self._view(f"已儲存輸出檔 {Path(path).name}")

    def load_output(self, path: str | Path) -> View:
        if self.running:
            return self._view("Run 執行中，請先 Clear")
        try:
            document = read_output(path)
        except (FormatError, OSError, UnicodeDecodeError) as error:
            return self._view("輸出檔讀取失敗", Alert("error", "輸出檔格式錯誤", _truncate(str(error))))
        self._reset_construction()
        self.points, self.output, self.output_name, self.mode = [], document, Path(path).name, Mode.OUTPUT
        self.source = f"輸出檔 {self.output_name}"
        return self._view(f"顯示輸出檔 {self.output_name}：{len(document.points)} 個 P、"
                          f"{len(document.segments)} 個 E (不重新計算)")

    def close(self) -> None:
        """關閉視窗時呼叫：關閉 generator 與測資檔。"""
        self._reset_construction()
        self._close_cases()
        if self.mode is Mode.RUNNING:
            self.mode = Mode.EDIT

    # ------------------------------------------------------------------ 內部

    def _reset_construction(self) -> None:
        if self.generator is not None:
            self.generator.close()
        self.generator, self.paused, self.merged, self.result = None, None, None, None
        self.phase, self.merges_done, self._run_drawing = None, 0, None
        if self.mode is Mode.RUNNING:
            self.mode = Mode.EDIT

    def _close_cases(self) -> None:
        if self.cases is not None:
            self.cases.close()
        self.cases = None

    def _drawing(self) -> Drawing:
        if self.mode is Mode.RUNNING and self._run_drawing is not None:
            return self._run_drawing
        if self.mode is Mode.OUTPUT and self.output is not None:
            segments = tuple(((x1, y1), (x2, y2)) for x1, y1, x2, y2 in self.output.segments)
            return Drawing(
                (PointLayer(Role.SITE, tuple(self.output.points)),),
                (SegmentLayer(Role.DIAGRAM, segments),),
                None,
            )
        if self.mode is Mode.DONE and self.result is not None:
            diagram = self.result.diagram
            return Drawing(
                (PointLayer(Role.SITE, tuple(diagram.points[i] for i in diagram.site_ids)),),
                (SegmentLayer(Role.DIAGRAM, drawing_segments(diagram.edges)),),
                None,
            )
        if self.mode is Mode.STEP and self.paused is not None:
            return self._step_drawing()
        if not self.points:
            return EMPTY_DRAWING
        return Drawing((PointLayer(Role.SITE, tuple(self.points)),), (), None)

    def _step_drawing(self) -> Drawing:
        """Step 三段（P4-D1）。A：左右子圖＋左右 hull；B：A＋本次 HP；C：合併後 VD（依左右著色）＋HP＋合併後 hull。"""
        left, right = self.paused.left, self.paused.right
        points = left.points
        left_ids, right_ids = set(left.site_ids), set(right.site_ids)
        point_layers = (
            PointLayer(Role.OTHER, tuple(p for i, p in enumerate(points) if i not in left_ids | right_ids)),
            PointLayer(Role.LEFT, tuple(points[i] for i in left.site_ids)),
            PointLayer(Role.RIGHT, tuple(points[i] for i in right.site_ids)),
        )
        merged = self.merged if self.phase in (Phase.HP, Phase.AFTER) else None
        if self.phase is Phase.AFTER and merged is not None:
            edges = merged.diagram.edges
            # 兩端都在同一側的 edge 依該側著色；跨左右的 edge 正是本次 HP（以 HP 圖層畫出）。
            segments = (
                SegmentLayer(Role.LEFT, drawing_segments(
                    tuple(e for e in edges if e.site_a in left_ids and e.site_b in left_ids))),
                SegmentLayer(Role.RIGHT, drawing_segments(
                    tuple(e for e in edges if e.site_a in right_ids and e.site_b in right_ids))),
                SegmentLayer(Role.HP, drawing_segments(merged.hp)),
            )
            outlines = tuple(o for o in (hull_outline(Role.HULL_MERGED, merged.diagram),) if o is not None)
            return Drawing(point_layers, segments, None, outlines, True)
        segments = [
            SegmentLayer(Role.LEFT, drawing_segments(left.edges)),
            SegmentLayer(Role.RIGHT, drawing_segments(right.edges)),
        ]
        if merged is not None:
            segments.append(SegmentLayer(Role.HP, drawing_segments(merged.hp)))
        outlines = tuple(
            o for o in (hull_outline(Role.HULL_LEFT, left), hull_outline(Role.HULL_RIGHT, right)) if o is not None
        )
        return Drawing(point_layers, tuple(segments), split_geometry(points, self.paused.split), outlines)

    def _info(self) -> Info:
        paused = self.paused if self.mode in (Mode.STEP, Mode.RUNNING) else None
        if self.mode is Mode.OUTPUT and self.output is not None:
            points = tuple(self.output.points)
            total = 0
        else:
            points = tuple(self.points)
            total = self.merge_total()
        done = total if self.mode is Mode.DONE else self.merges_done
        stepping = self.mode is Mode.STEP and self.phase is not None
        current = (self.merges_done + 1 if self.phase is Phase.BEFORE else self.merges_done) if stepping else None
        return Info(
            mode_label=self.mode.value,
            engine_label=self.engine_label,
            source_label=self.source,
            points=points,
            unique_count=len(set(points)),
            merge_done=done,
            merge_total=total,
            depth=paused.depth if paused else None,
            left_size=len(paused.left.site_ids) if paused else None,
            right_size=len(paused.right.site_ids) if paused else None,
            split_text=split_description(paused.left.points, paused.split) if paused else None,
            phase_label=self.phase.value if stepping else None,
            merge_current=current,
        )

    def _view(self, status: str, alert: Alert | None = None) -> View:
        drawing = self._drawing()
        # Run 期間沿用同一個 Drawing 物件，先比 identity；其餘情況內容相同（例如只改狀態列）也不遞增。
        if drawing is not self._last_drawing and drawing != self._last_drawing:
            self._draw_version += 1
        self._last_drawing = drawing
        return View(
            self.mode, drawing, self._info(), status, alert, self.enabled(), self.running, self._draw_version,
            not self.running,
        )

    def view(self) -> View:
        """目前狀態（初始畫面）。"""
        return self._view("點選畫布新增點，或載入測資檔")
