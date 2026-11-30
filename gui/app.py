# Copyright (c) 2026 NitanCos
# NSYSU Design and Analysis of Algorithms — Term Project: Voronoi Diagram (Divide-and-Conquer)

"""tkinter view：只把 `GuiController` 回傳的 View 畫出來，並把使用者事件轉交 controller。

外觀為淺色霧面玻璃風格（學生決定），全部以標準 tkinter Canvas 自繪；常數集中於 `gui/theme.py`。
600×600 繪圖畫布為純白、highlightthickness=0、borderwidth=0，畫布像素即資料座標（y 向下）；
玻璃面板畫在畫布外圍的背景 Canvas 上，不影響繪圖畫布的座標與尺寸。不使用 -alpha，
不指定字型家族（系統預設；Windows 繁中實測為 Microsoft JhengHei UI），不呼叫 tk scaling 等 DPI 相關設定。
畫布只在 `View.draw_version` 改變時重畫；cursor 只在值改變時設定（configure 會讓 Tk 重畫整張畫布）。
"""

import math
import sys
import tkinter as tk
import traceback
from tkinter import filedialog, messagebox, ttk
from tkinter import font as tkfont

from gui import theme
from gui.controller import ENGINE_CHOICES, Action, GuiController, Mode, Role, View

RUN_YIELD_MS = 1

POINT_STYLE = {
    Role.LEFT: ("circle", theme.COLOR_LEFT, theme.COLOR_LEFT),
    Role.RIGHT: ("square", theme.COLOR_RIGHT, theme.COLOR_RIGHT),
    Role.OTHER: ("circle", theme.COLOR_OTHER_FILL, theme.COLOR_OTHER_OUTLINE),
    Role.SITE: ("circle", theme.COLOR_SITE, theme.COLOR_SITE),
}
SEGMENT_STYLE = {
    Role.LEFT: (theme.COLOR_LEFT, theme.SUBDIAGRAM_WIDTH, None),
    Role.RIGHT: (theme.COLOR_RIGHT, theme.SUBDIAGRAM_WIDTH, None),
    Role.HP: (theme.COLOR_HP, theme.HP_WIDTH, theme.HP_DASH),
    Role.DIAGRAM: (theme.COLOR_DIAGRAM, theme.DIAGRAM_WIDTH, None),
}
OUTLINE_STYLE = {  # convex hull（P4-D1）：細點狀虛線
    Role.HULL_LEFT: (theme.COLOR_HULL_LEFT, theme.HULL_WIDTH, theme.HULL_DASH),
    Role.HULL_RIGHT: (theme.COLOR_HULL_RIGHT, theme.HULL_WIDTH, theme.HULL_DASH),
    Role.HULL_MERGED: (theme.COLOR_HULL_MERGED, theme.HULL_WIDTH, theme.HULL_DASH),
}
BUTTON_LAYOUT = (
    (Action.LOAD_INPUT, Action.NEXT_CASE),
    (Action.STEP, Action.RUN),
    (Action.CLEAR, Action.SAVE_OUTPUT),
    (Action.LOAD_OUTPUT,),
)
ACCENT_ACTIONS = {Action.RUN}
FILE_TYPES_INPUT = (("測資檔", "*.in *.txt"), ("所有檔案", "*.*"))
FILE_TYPES_OUTPUT = (("輸出文字檔", "*.txt"), ("所有檔案", "*.*"))
# 圖例：Step 依三段切換（P4-D1）；最終結果與輸出檔顯示站點與 Voronoi 邊；編輯中只有站點。最多兩列。
LEGENDS = {
    "step_before": ((Role.LEFT, "S_L"), (Role.RIGHT, "S_R"), (Role.HULL_LEFT, "S_L hull"),
                    (Role.HULL_RIGHT, "S_R hull"), (None, "分割")),
    "step_hp": ((Role.LEFT, "S_L"), (Role.RIGHT, "S_R"), (Role.HULL_LEFT, "S_L hull"),
                (Role.HULL_RIGHT, "S_R hull"), (Role.HP, "本次 HP"), (None, "分割")),
    "step_after": ((Role.LEFT, "S_L"), (Role.RIGHT, "S_R"), (Role.HP, "本次 HP"),
                   (Role.HULL_MERGED, "合併後 hull")),
    "result": ((Role.SITE, "站點"), (Role.DIAGRAM, "Voronoi 邊")),
    "input": ((Role.SITE, "站點"),),
}


def rounded_rect(canvas: tk.Canvas, x0, y0, x1, y1, radius, **options) -> int:
    """以 smooth polygon 畫圓角矩形（radius 不超過半高／半寬）。"""
    r = min(radius, (x1 - x0) / 2, (y1 - y0) / 2)
    points = (
        x0 + r, y0, x1 - r, y0, x1, y0, x1, y0 + r, x1, y1 - r, x1, y1,
        x1 - r, y1, x0 + r, y1, x0, y1, x0, y1 - r, x0, y0 + r, x0, y0,
    )
    return canvas.create_polygon(points, smooth=True, **options)


def capsule_points(x0, y0, x1, y1) -> list[float]:
    """真正膠囊形（兩端半圓，半徑＝高度一半）的折線頂點，順時針自頂邊左端起。"""
    r = (y1 - y0) / 2
    cy, left, right = y0 + r, x0 + r, x1 - r
    steps = theme.CAPSULE_SEGMENTS
    points: list[float] = []
    for i in range(steps + 1):  # 右端：上 → 下
        angle = -math.pi / 2 + math.pi * i / steps
        points += (right + r * math.cos(angle), cy + r * math.sin(angle))
    for i in range(steps + 1):  # 左端：下 → 上
        angle = math.pi / 2 + math.pi * i / steps
        points += (left + r * math.cos(angle), cy + r * math.sin(angle))
    return points


def capsule_span(x0, y0, x1, y1, y) -> tuple[float, float]:
    """膠囊在高度 y 的左右邊界（供高光漸層裁到膠囊內）。"""
    r = (y1 - y0) / 2
    half = math.sqrt(max(r * r - (y - y0 - r) ** 2, 0.0))
    return x0 + r - half, x1 - r + half


def draw_glass_panel(canvas: tk.Canvas, x0, y0, x1, y1, shadow_base: str) -> None:
    """多層淡色圓角矩形陰影＋不透明淺色面板＋1px 半白內描邊＋頂部 1px 白色高光。"""
    layers = theme.SHADOW_LAYERS
    for layer in range(layers, 0, -1):
        spread = layer * theme.SHADOW_SPREAD
        color = theme.mix(theme.SHADOW_DARKEST, shadow_base, layer / (layers + 1))
        rounded_rect(
            canvas, x0 - spread, y0 - spread + theme.SHADOW_OFFSET_Y,
            x1 + spread, y1 + spread + theme.SHADOW_OFFSET_Y,
            theme.PANEL_RADIUS + spread, fill=color, outline="",
        )
    rounded_rect(canvas, x0, y0, x1, y1, theme.PANEL_RADIUS, fill=theme.PANEL_FILL, outline=theme.PANEL_OUTLINE)
    rounded_rect(
        canvas, x0 + 1, y0 + 1, x1 - 1, y1 - 1, theme.PANEL_RADIUS - 1, fill="", outline=theme.PANEL_INNER_OUTLINE,
    )
    inset = theme.PANEL_RADIUS * 0.6
    canvas.create_line(
        x0 + inset, y0 + 1, x1 - inset, y0 + 1,
        fill=theme.PANEL_HIGHLIGHT, width=theme.PANEL_HIGHLIGHT_WIDTH,
    )


class PillButton(tk.Canvas):
    """膠囊形按鈕：normal／hover／pressed／disabled 四種外觀；可用時游標為手形。"""

    def __init__(self, master, text: str, command, width: int, font, accent: bool = False) -> None:
        height = font.metrics("linespace") + 2 * theme.BUTTON_PAD_Y
        super().__init__(
            master, width=width, height=height, bg=theme.PANEL_FILL,
            highlightthickness=0, borderwidth=0, cursor=theme.CURSOR_ENABLED,
        )
        self.text, self.command, self.font = text, command, font
        self.palette = theme.BUTTON_ACCENT if accent else theme.BUTTON
        self.size = (width, height)
        self.enabled = True
        self._hover = self._pressed = False
        self.bind("<Enter>", lambda _: self._set(hover=True))
        self.bind("<Leave>", lambda _: self._set(hover=False, pressed=False))
        self.bind("<ButtonPress-1>", lambda _: self._set(pressed=True))
        self.bind("<ButtonRelease-1>", self._release)
        self._redraw()

    @property
    def state(self) -> str:
        if not self.enabled:
            return "disabled"
        if self._pressed:
            return "pressed"
        return "hover" if self._hover else "normal"

    def set_enabled(self, enabled: bool) -> None:
        if enabled != self.enabled:
            self.enabled = enabled
            self._pressed = False
            self.configure(cursor=theme.CURSOR_ENABLED if enabled else theme.CURSOR_DISABLED)
            self._redraw()

    def invoke(self) -> None:
        if self.enabled:
            self.command()

    def _set(self, **flags) -> None:
        self._hover = flags.get("hover", self._hover)
        self._pressed = flags.get("pressed", self._pressed) and self.enabled
        self._redraw()

    def _release(self, event) -> None:
        width, height = self.size
        inside = 0 <= event.x < width and 0 <= event.y < height
        fire = self._pressed and inside
        self._set(pressed=False)
        if fire:
            self.invoke()

    def _redraw(self) -> None:
        """膠囊底色 → 上半部淡白高光漸層（逐列裁到膠囊內）→ 1px 外框 → 文字。"""
        width, height = self.size
        fill, outline, text = self.palette[self.state]
        box = (1, 1, width - 1, height - 1)
        self.delete("all")
        shape = capsule_points(*box)
        self.create_polygon(shape, fill=fill, outline="")
        if self.state in theme.BUTTON_GLOSS_STATES:
            top, middle = box[1] + 1, (box[1] + box[3]) / 2
            for y in range(int(top), int(middle)):
                strength = theme.BUTTON_GLOSS_STRENGTH * (1 - (y - top) / (middle - top))
                x0, x1 = capsule_span(*box, y + 0.5)
                self.create_line(
                    x0 + 1, y, x1 - 1, y, fill=theme.mix(fill, theme.BUTTON_GLOSS, strength), tags="gloss",
                )
        self.create_polygon(shape, fill="", outline=outline)
        self.create_text(width / 2, height / 2, text=self.text, fill=text, font=self.font)


class SegmentButton(PillButton):
    """engine 切換的分段按鈕（P2-D3）：選中時改用主色調；外觀與 PillButton 相同。"""

    def __init__(self, master, text: str, command, width: int, font) -> None:
        super().__init__(master, text, command, width, font)
        self.selected = False
        self.palette = theme.SEGMENT

    def set_selected(self, selected: bool) -> None:
        if selected != self.selected:
            self.selected = selected
            self.palette = theme.SEGMENT_SELECTED if selected else theme.SEGMENT
            self._redraw()


class VoronoiApp:
    """主視窗；`buttons`、`engine_buttons` 與 `canvas` 公開供 smoke test 檢查。"""

    def __init__(self, root: tk.Tk, controller: GuiController | None = None) -> None:
        self.root = root
        self.controller = controller or GuiController()
        self._after_id: str | None = None
        self._drawn_version: int | None = None
        self._legend_kind: str | None = None
        self._listed: tuple | None = None
        self.font = tkfont.nametofont("TkDefaultFont")
        self.heading_font = tkfont.nametofont("TkHeadingFont")
        root.title("Voronoi Diagram — Divide-and-Conquer")
        root.resizable(False, False)
        root.protocol("WM_DELETE_WINDOW", self.close)
        root.report_callback_exception = self._unexpected
        self._build()
        self.render(self.controller.view())

    # ------------------------------------------------------------------ 版面

    def _build(self) -> None:
        margin, pad, size = theme.WINDOW_MARGIN, theme.PANEL_PADDING, theme.CANVAS_SIZE
        draw_box = (margin, margin, margin + 2 * pad + size, margin + 2 * pad + size)
        side_x0 = draw_box[2] + theme.PANEL_GAP
        side_box = (side_x0, margin, side_x0 + theme.SIDE_PANEL_WIDTH, draw_box[3])
        width, height = side_box[2] + margin, draw_box[3] + margin

        self.backdrop = tk.Canvas(self.root, width=width, height=height, highlightthickness=0, borderwidth=0)
        self.backdrop.pack()
        band = theme.GRADIENT_BAND
        for y in range(0, height, band):
            color = theme.mix(theme.BACKGROUND_TOP, theme.BACKGROUND_BOTTOM, y / height)
            self.backdrop.create_rectangle(0, y, width, y + band, fill=color, outline="")
        middle = theme.mix(theme.BACKGROUND_TOP, theme.BACKGROUND_BOTTOM, 0.5)
        draw_glass_panel(self.backdrop, *draw_box, middle)
        draw_glass_panel(self.backdrop, *side_box, middle)

        # 繪圖畫布：純白、無邊框、座標 1:1。
        self.canvas = tk.Canvas(
            self.backdrop, width=size, height=size, bg=theme.CANVAS_BG,
            highlightthickness=0, borderwidth=0,
        )
        self.backdrop.create_window(margin + pad, margin + pad, window=self.canvas, anchor="nw")
        self.canvas.bind("<Button-1>", self._click)

        inner_width = theme.SIDE_PANEL_WIDTH - 2 * pad
        side = tk.Frame(self.backdrop, bg=theme.PANEL_FILL, width=inner_width, height=size)
        side.pack_propagate(False)
        self.backdrop.create_window(side_x0 + pad, margin + pad, window=side, anchor="nw")
        self._build_side(side, inner_width)

    def _label(self, master, text="", muted=False, **options) -> tk.Label:
        return tk.Label(
            master, text=text, bg=theme.PANEL_FILL, fg=theme.TEXT_MUTED if muted else theme.TEXT,
            anchor="w", justify="left", **options,
        )

    def _build_side(self, side: tk.Frame, inner_width: int) -> None:
        # 副標題已移除（P4-D1）：圖例改為兩列，空出一行給點座標列表（視窗標題已有 Divide-and-Conquer）。
        self._label(side, "Voronoi Diagram", font=self.heading_font).pack(fill="x")
        chip_height = self.font.metrics("linespace") + 6
        chip_width = max(self.font.measure(mode.value) for mode in Mode) + 2 * theme.BUTTON_PAD_X
        self.mode_chip = tk.Canvas(
            side, width=min(chip_width, inner_width), height=chip_height,
            bg=theme.PANEL_FILL, highlightthickness=0, borderwidth=0,
        )
        self.mode_chip.pack(anchor="w", pady=(theme.SECTION_GAP // 2, 0))

        gap = theme.BUTTON_GAP
        half = (inner_width - gap) // 2
        # 「Engine」標籤與分段按鈕同列；資訊區不另列 engine（F-W2：Windows 字型下點座標列表被擠到約 3 行）。
        segments = tk.Frame(side, bg=theme.PANEL_FILL)
        segments.pack(fill="x", pady=(theme.SECTION_GAP // 2, 0))
        self.engine_label = self._label(segments, theme.ENGINE_SECTION_LABEL, muted=True)
        self.engine_label.grid(row=0, column=0, sticky="w", padx=(0, gap))
        segment_width = (inner_width - self.engine_label.winfo_reqwidth() - 2 * gap) // 2
        self.engine_buttons: dict[str, SegmentButton] = {}
        for column, (key, label, _) in enumerate(ENGINE_CHOICES, 1):
            button = SegmentButton(segments, label, lambda key=key: self._switch_engine(key), segment_width, self.font)
            button.grid(row=0, column=column, sticky="w", padx=(0, gap if column == 1 else 0))
            self.engine_buttons[key] = button

        grid = tk.Frame(side, bg=theme.PANEL_FILL)
        grid.pack(fill="x", pady=(theme.SECTION_GAP, 0))
        self.buttons: dict[Action, PillButton] = {}
        handlers = {
            Action.LOAD_INPUT: self._load_input, Action.NEXT_CASE: self._next_case,
            Action.STEP: self._step, Action.RUN: self._run, Action.CLEAR: self._clear,
            Action.SAVE_OUTPUT: self._save_output, Action.LOAD_OUTPUT: self._load_output,
        }
        for row, actions in enumerate(BUTTON_LAYOUT):
            for column, action in enumerate(actions):
                full = len(actions) == 1
                button = PillButton(
                    grid, action.value, handlers[action], inner_width if full else half,
                    self.font, accent=action in ACCENT_ACTIONS,
                )
                button.grid(
                    row=row, column=column, columnspan=2 if full else 1, sticky="w",
                    padx=(0, gap if column == 0 and not full else 0), pady=(0, gap),
                )
                self.buttons[action] = button

        self.status = self._label(side, wraplength=inner_width)
        self.status.pack(fill="x", pady=(theme.SECTION_GAP // 2, theme.SECTION_GAP))

        info = tk.Frame(side, bg=theme.PANEL_FILL)
        info.pack(fill="x")
        info.columnconfigure(1, weight=1)
        self.info_values: dict[str, tk.Label] = {}
        rows = (
            ("source", "資料"), ("count", "點數"), ("merge", "merge 進度"),
            ("depth", "遞迴深度"), ("sizes", "|S_L| / |S_R|"), ("split", "分割線"),
        )
        titles = [self._label(info, title, muted=True) for _, title in rows]
        # 值欄換行寬度＝標題欄右側的實際可用寬度（F-W2：「分割線」長文字少換一行，點座標列表保留至少 5 行）。
        value_space = inner_width - max(title.winfo_reqwidth() for title in titles) - 8
        for row, ((key, _), title) in enumerate(zip(rows, titles)):
            title.grid(row=row, column=0, sticky="nw", pady=theme.INFO_ROW_GAP)
            value = self._label(info)
            value.configure(wraplength=value_space - value.winfo_reqwidth())  # 空 Label 的 reqwidth 即左右內距
            value.grid(row=row, column=1, sticky="w", padx=(8, 0), pady=theme.INFO_ROW_GAP)
            self.info_values[key] = value

        self._build_legend(side, inner_width)

        self._label(side, "點座標", muted=True).pack(fill="x", pady=(theme.SECTION_GAP, 2))
        box = tk.Frame(side, bg=theme.LIST_OUTLINE, padx=1, pady=1)
        box.pack(fill="both", expand=True)
        scrollbar = ttk.Scrollbar(box, orient="vertical")
        self.point_list = tk.Listbox(
            box, bg=theme.LIST_FILL, fg=theme.TEXT, relief="flat", borderwidth=0,
            highlightthickness=0, activestyle="none", selectbackground=theme.LIST_SELECT,
            selectforeground=theme.TEXT, yscrollcommand=scrollbar.set,
        )
        scrollbar.configure(command=self.point_list.yview)
        scrollbar.pack(side="right", fill="y")
        self.point_list.pack(side="left", fill="both", expand=True)

    def _build_legend(self, side: tk.Frame, inner_width: int) -> None:
        self._legend_row = self.font.metrics("linespace") + 4
        self.legend = tk.Canvas(
            side, width=inner_width, height=self._legend_row * theme.LEGEND_ROWS, bg=theme.PANEL_FILL,
            highlightthickness=0, borderwidth=0,
        )
        self.legend.pack(fill="x", pady=(theme.SECTION_GAP // 2, 0))

    def _render_legend(self, kind: str) -> None:
        """依模式切換圖例（`LEGENDS`）；種類不變時不重畫。一列放不下時換到下一列（最多 LEGEND_ROWS 列）。"""
        if kind == self._legend_kind:
            return
        self._legend_kind = kind
        legend = self.legend
        legend.delete("all")
        width, row, sample = int(legend.cget("width")), self._legend_row, theme.LEGEND_SAMPLE
        x, y = 0, row / 2
        for role, label in LEGENDS[kind]:
            if x > 0 and x + sample + 4 + self.font.measure(label) > width:
                x, y = 0, y + row
            if role is None:
                legend.create_line(x, y, x + sample, y, fill=theme.COLOR_SPLIT, dash=theme.SPLIT_DASH)
            elif role is Role.SITE:
                self._draw_point(legend, x + sample / 2, y, role)
            else:
                color, line_width, dash = OUTLINE_STYLE.get(role) or SEGMENT_STYLE[role]
                legend.create_line(x, y, x + sample, y, fill=color, width=line_width, dash=dash)
                if role in POINT_STYLE:
                    self._draw_point(legend, x + sample / 2, y, role)
            text = legend.create_text(x + sample + 4, y, text=label, anchor="w", fill=theme.TEXT, font=self.font)
            x = legend.bbox(text)[2] + 12

    @staticmethod
    def legend_kind(view: View) -> str:
        roles = {layer.role for layer in view.drawing.points}
        if roles & {Role.LEFT, Role.RIGHT}:
            if any(layer.role is Role.HULL_MERGED for layer in view.drawing.outlines):
                return "step_after"
            if any(layer.role is Role.HP for layer in view.drawing.segments):
                return "step_hp"
            return "step_before"
        if view.mode in (Mode.DONE, Mode.OUTPUT):
            return "result"
        return "input"

    # ------------------------------------------------------------------ 繪製

    def render(self, view: View) -> None:
        if view.draw_version != self._drawn_version:
            self._draw(view.drawing)
            self._drawn_version = view.draw_version
        for action, button in self.buttons.items():
            button.set_enabled(action in view.enabled)
        for key, label, _ in ENGINE_CHOICES:
            button = self.engine_buttons[key]
            button.set_selected(label == view.info.engine_label)
            button.set_enabled(view.engine_switchable)
        cursor = "crosshair" if Action.CANVAS_CLICK in view.enabled else "watch"
        if self.canvas.cget("cursor") != cursor:  # 值相同也 configure 會重畫整張畫布（F-W1）
            self.canvas.configure(cursor=cursor)
        self._render_legend(self.legend_kind(view))
        self._render_info(view)
        self.status.configure(text=view.status)
        self._render_chip(view.mode)
        if view.alert is not None:
            show = messagebox.showerror if view.alert.kind == "error" else messagebox.showinfo
            show(view.alert.title, view.alert.text, parent=self.root)

    def _draw(self, drawing) -> None:
        """疊放：VD → hull → 分割線 → HP → 點；Phase C（`outlines_on_top`）為 VD → HP → hull → 點。"""
        canvas = self.canvas
        canvas.delete("all")
        for layer in drawing.segments:
            if layer.role is not Role.HP:
                self._draw_segments(layer)
        if not drawing.outlines_on_top:
            self._draw_outlines(drawing.outlines)
        split = drawing.split
        if split is not None:
            canvas.create_line(
                split.x, 0, split.x, theme.CANVAS_SIZE, fill=theme.COLOR_SPLIT,
                width=theme.SPLIT_WIDTH, dash=theme.SPLIT_DASH,
            )
        for layer in drawing.segments:
            if layer.role is Role.HP:
                self._draw_segments(layer)
        if drawing.outlines_on_top:
            self._draw_outlines(drawing.outlines)
        for layer in drawing.points:
            for x, y in layer.points:
                self._draw_point(canvas, x, y, layer.role)
        if split is not None and split.marker_y is not None:
            self._draw_split_marker(split.x, split.marker_y)

    def _draw_segments(self, layer) -> None:
        color, width, dash = SEGMENT_STYLE[layer.role]
        for (x1, y1), (x2, y2) in layer.segments:
            self.canvas.create_line(x1, y1, x2, y2, fill=color, width=width, dash=dash)

    def _draw_outlines(self, outlines) -> None:
        """convex hull：≥3 點為封閉折線（回到起點），2 點為線段；tag `hull` 供測試辨識。"""
        for layer in outlines:
            color, width, dash = OUTLINE_STYLE[layer.role]
            vertices = (*layer.points, layer.points[0]) if layer.closed else layer.points
            coords = [value for point in vertices for value in point]
            self.canvas.create_line(*coords, fill=color, width=width, dash=dash, tags=("hull", layer.role.name))

    @staticmethod
    def _draw_point(canvas: tk.Canvas, x: float, y: float, role: Role) -> None:
        shape, fill, outline = POINT_STYLE[role]
        if shape == "square":
            h = theme.SQUARE_HALF
            canvas.create_rectangle(x - h, y - h, x + h, y + h, fill=fill, outline=outline)
        else:
            r = theme.POINT_RADIUS
            canvas.create_oval(x - r, y - r, x + r, y + r, fill=fill, outline=outline)

    def _draw_split_marker(self, x: float, y: float) -> None:
        """x 相同時的 y 切分標記：橫向短粗線＋空心菱形＋文字。"""
        bar, d = theme.MARKER_HALF_BAR, theme.MARKER_DIAMOND
        self.canvas.create_line(
            x - bar, y, x + bar, y, fill=theme.COLOR_SPLIT, width=theme.MARKER_BAR_WIDTH,
        )
        self.canvas.create_polygon(
            x, y - d, x + d, y, x, y + d, x - d, y, fill=theme.CANVAS_BG, outline=theme.COLOR_SPLIT, width=2,
        )
        offset = theme.MARKER_LABEL_OFFSET
        anchor = "e" if x > theme.CANVAS_SIZE / 2 else "w"
        self.canvas.create_text(
            x - bar - offset if anchor == "e" else x + bar + offset, y,
            text="依 y 切分", anchor=anchor, fill=theme.COLOR_SPLIT, font=self.font,
        )

    def _render_info(self, view: View) -> None:
        info = view.info
        dash = "—"
        values = {
            "source": info.source_label,
            "count": f"{len(info.points)} (不重複 {info.unique_count})",
            # Step 暫停時顯示正在進行的第幾次 merge 與段落（P4-D1），例如「3 / 15 (畫出 HP)」。
            "merge": (f"{info.merge_current} / {info.merge_total} ({info.phase_label})" if info.phase_label
                      else f"{info.merge_done} / {info.merge_total}"),
            "depth": dash if info.depth is None else str(info.depth),
            "sizes": dash if info.left_size is None else f"{info.left_size} / {info.right_size}",
            "split": info.split_text or dash,
        }
        for key, text in values.items():
            self.info_values[key].configure(text=text)
        if info.points != self._listed:
            self.point_list.delete(0, "end")
            self.point_list.insert(
                "end", *(f"{index:>4}   ({x:g}, {y:g})" for index, (x, y) in enumerate(info.points, 1))
            )
            self._listed = info.points

    def _render_chip(self, mode: Mode) -> None:
        chip = self.mode_chip
        chip.delete("all")
        fill, text = theme.MODE_CHIP[mode.name]
        width, height = int(chip.cget("width")), int(chip.cget("height"))
        label = mode.value
        x1 = min(self.font.measure(label) + 2 * theme.BUTTON_PAD_X, width)
        chip.create_polygon(capsule_points(1, 1, x1 - 1, height - 1), fill=fill, outline="")
        chip.create_text(x1 / 2, height / 2, text=label, fill=text, font=self.font)

    # ------------------------------------------------------------------ 事件

    def _click(self, event) -> None:
        if Action.CANVAS_CLICK in self.controller.enabled():
            self.render(self.controller.add_point(event.x, event.y))

    def _load_input(self) -> None:
        path = filedialog.askopenfilename(parent=self.root, title="載入測資檔", filetypes=FILE_TYPES_INPUT)
        if path:
            self.render(self.controller.load_input(path))

    def _next_case(self) -> None:
        self.render(self.controller.next_case())

    def _step(self) -> None:
        self.render(self.controller.step())

    def _run(self) -> None:
        self._cancel_run()
        self._run_batch()

    def _run_batch(self) -> None:
        self._after_id = None
        view = self.controller.run_chunk()
        self.render(view)
        if view.running:
            self._after_id = self.root.after(RUN_YIELD_MS, self._continue_run)

    def _continue_run(self) -> None:
        # Clear 之後即使有殘留排程，也不得重新開始 Run。
        if self.controller.running:
            self._run_batch()
        else:
            self._after_id = None

    def _cancel_run(self) -> None:
        if self._after_id is not None:
            self.root.after_cancel(self._after_id)
            self._after_id = None

    def _switch_engine(self, key: str) -> None:
        if self.controller.running:
            return
        self.render(self.controller.set_engine(key))

    def _clear(self) -> None:
        self._cancel_run()
        self.render(self.controller.clear())

    def _save_output(self) -> None:
        blocker = self.controller.save_blocker()
        if blocker is not None:
            messagebox.showinfo("無法儲存", blocker, parent=self.root)
            return
        path = filedialog.asksaveasfilename(
            parent=self.root, title="儲存輸出檔", defaultextension=".txt", filetypes=FILE_TYPES_OUTPUT,
        )
        if path:
            self.render(self.controller.save_output(path))

    def _load_output(self) -> None:
        path = filedialog.askopenfilename(parent=self.root, title="載入輸出檔", filetypes=FILE_TYPES_OUTPUT)
        if path:
            self.render(self.controller.load_output(path))

    def _unexpected(self, exc_type, value, tb) -> None:
        traceback.print_exception(exc_type, value, tb, file=sys.stderr)
        self._cancel_run()
        self.render(self.controller.abort(f"{exc_type.__name__}: {value}"))

    def close(self) -> None:
        self._cancel_run()
        self.controller.close()
        self.root.destroy()


def main() -> None:
    root = tk.Tk()
    VoronoiApp(root)
    root.mainloop()
