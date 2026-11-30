# Copyright (c) 2026 NitanCos
# NSYSU Design and Analysis of Algorithms — Term Project: Voronoi Diagram (Divide-and-Conquer)

"""GUI 外觀常數：顏色、圓角、間距、陰影、線寬（學生決定的淺色霧面玻璃風格）。

玻璃感只以 Canvas 自繪模擬：淡藍灰漸層背景、實際不透明的圓角淺色面板（頂部 1px 白色高光、
1px 半白內描邊）、多層淡色圓角矩形陰影、真正膠囊形按鈕（圓角＝高度一半、上半部淡白高光漸層）。
仍維持「不要太透」；不對視窗使用 -alpha，不指定字型家族（系統預設）。
尺寸為畫面像素，不依特定 DPI 計算；600×600 繪圖畫布維持純白，座標 1:1。
繪圖配色採 Okabe–Ito 色盲友善色，並以點形狀與線型雙重區分 S_L／S_R／HP。
本模組不 import tkinter。
"""

# ------------------------------------------------------------------ 視窗與面板版面

CANVAS_SIZE = 600
WINDOW_MARGIN = 24
PANEL_PADDING = 16
PANEL_GAP = 20
SIDE_PANEL_WIDTH = 300
PANEL_RADIUS = 18
SECTION_GAP = 10

BACKGROUND_TOP = "#EEF2F7"
BACKGROUND_BOTTOM = "#D5DEE9"
GRADIENT_BAND = 2

PANEL_FILL = "#F6F8FB"
PANEL_OUTLINE = "#D3DBE5"
PANEL_HIGHLIGHT = "#FFFFFF"
PANEL_HIGHLIGHT_WIDTH = 1
PANEL_INNER_OUTLINE = "#FAFCFD"   # 半白內描邊：mix(PANEL_FILL, 白, 0.5)，內縮 1px

SHADOW_LAYERS = 6
SHADOW_SPREAD = 2
SHADOW_OFFSET_Y = 4
SHADOW_DARKEST = "#AEB9C8"

# ------------------------------------------------------------------ 文字與資訊區

TEXT = "#1F2933"
TEXT_MUTED = "#5B6775"
LIST_FILL = "#FCFDFE"
LIST_OUTLINE = "#D3DBE5"
LIST_SELECT = "#DCE7F3"
INFO_ROW_GAP = 2

# ------------------------------------------------------------------ 膠囊按鈕

BUTTON_PAD_X = 14
BUTTON_PAD_Y = 7
BUTTON_GAP = 8
CURSOR_ENABLED = "hand2"
CURSOR_DISABLED = "arrow"
CAPSULE_SEGMENTS = 12             # 膠囊每個半圓端的折線段數

# 狀態 → (填色, 外框, 文字)；hover 加深底色並以 1px 主色調描邊，與 normal 明顯可辨。
BUTTON = {
    "normal": ("#E8EDF4", "#C8D2DE", TEXT),
    "hover": ("#D3DFEC", "#2F6FA7", TEXT),
    "pressed": ("#CAD6E3", "#A9B8C9", TEXT),
    "disabled": ("#EFF1F4", "#E0E4E9", "#A3ABB5"),
}
BUTTON_ACCENT = {
    "normal": ("#2F6FA7", "#285F8F", "#FFFFFF"),
    "hover": ("#285F8F", "#163A5A", "#FFFFFF"),
    "pressed": ("#1F4A70", "#1A3F60", "#FFFFFF"),
    "disabled": ("#EFF1F4", "#E0E4E9", "#A3ABB5"),
}
# engine 切換的分段按鈕（P2-D3）：未選中沿用一般按鈕；選中為主色調。外觀與膠囊按鈕相同（D-15、D-19）。
SEGMENT = BUTTON
SEGMENT_SELECTED = {
    "normal": ("#2F6FA7", "#285F8F", "#FFFFFF"),
    "hover": ("#285F8F", "#163A5A", "#FFFFFF"),
    "pressed": ("#1F4A70", "#1A3F60", "#FFFFFF"),
    "disabled": ("#C9D5E2", "#B8C6D5", "#F4F7FA"),
}
ENGINE_SECTION_LABEL = "Engine"
# 上半部淡白高光漸層（normal／hover）：頂端混入白色 BUTTON_GLOSS_STRENGTH，到中線漸變為 0。
BUTTON_GLOSS = "#FFFFFF"
BUTTON_GLOSS_STRENGTH = 0.55
BUTTON_GLOSS_STATES = ("normal", "hover")

# 模式標籤（膠囊）：模式名稱 → (填色, 文字)
MODE_CHIP = {
    "EDIT": ("#E3E9F1", TEXT),
    "STEP": ("#D6E6F4", "#0B4F7C"),
    "RUNNING": ("#F6E3D3", "#8A3B00"),
    "DONE": ("#DDEEE6", "#1E5B44"),
    "OUTPUT": ("#ECE2EF", "#5E3A6B"),
}

# ------------------------------------------------------------------ 繪圖（Okabe–Ito＋形狀／線型）

CANVAS_BG = "#FFFFFF"
COLOR_LEFT = "#0072B2"          # 顏色 A：S_L 點（實心圓）與 VD(S_L)
COLOR_RIGHT = "#D55E00"         # 顏色 B：S_R 點（實心方形）與 VD(S_R)
COLOR_HP = "#CC79A7"            # 顏色 C：本次 merge 的 HP（粗虛線）
# convex hull（P4-D1）：左右沿用 A、B 的同色系（Okabe–Ito 天藍、橙），合併後為藍綠；一律點狀虛線，與 VD 實線、HP 與分割線的虛線區分。
COLOR_HULL_LEFT = "#56B4E9"
COLOR_HULL_RIGHT = "#E69F00"
COLOR_HULL_MERGED = "#009E73"
COLOR_OTHER_FILL = "#BDBDBD"    # 其他點：灰色圓
COLOR_OTHER_OUTLINE = "#757575"
COLOR_SPLIT = "#444444"         # 分割線與 y 切分標記
COLOR_DIAGRAM = "#000000"       # 最終 VD／輸出檔 E
COLOR_SITE = "#1A1A1A"          # 站點（輸入點／最終點／輸出檔 P）：近黑色，不與 S_L 藍色混淆

SUBDIAGRAM_WIDTH = 2
DIAGRAM_WIDTH = 2
HP_WIDTH = 3
HP_DASH = (8, 4)
SPLIT_WIDTH = 1
SPLIT_DASH = (4, 4)
HULL_WIDTH = 2                  # Tk 在 Windows 上線寬取整數，不用 1.5
HULL_DASH = (2, 4)
LEGEND_ROWS = 2                 # 圖例最多兩列（Step 的 Phase B 有六項）
POINT_RADIUS = 3
SQUARE_HALF = 3
MARKER_HALF_BAR = 12
MARKER_BAR_WIDTH = 3
MARKER_DIAMOND = 5
MARKER_LABEL_OFFSET = 10
LEGEND_SAMPLE = 22


def mix(start: str, end: str, ratio: float) -> str:
    """兩個 #RRGGBB 顏色線性內插（ratio=0 為 start，1 為 end）；漸層與陰影使用。"""
    a = [int(start[i:i + 2], 16) for i in (1, 3, 5)]
    b = [int(end[i:i + 2], 16) for i in (1, 3, 5)]
    return "#" + "".join(f"{round(x + (y - x) * ratio):02X}" for x, y in zip(a, b))
