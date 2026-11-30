# Voronoi Diagram — Divide-and-Conquer

[English](README.md) | 繁體中文

以 Divide-and-Conquer 建構平面 Voronoi diagram 的 Python 實作，附 tkinter 圖形介面，可逐步觀察每一次 merge。
國立中山大學「演算法設計與分析」期末專案。

## 功能

- 兩個可切換的 engine，結果完全相同：
  - **DCEL**（預設）：以 DCEL 維護子圖，merge 時只走訪局部結構。整體 O(n log n · log max(2, K))，K 為單一事件上共圓的點數；一般位置為 O(n log n)。
  - **Baseline**：直接實作的版本，每次 merge 為 O(n²)，作為對照與測試參考。
- 拓撲判斷全部以整數精確計算，不使用浮點容差；可正確處理共線、共圓與重複點。
- 逐步顯示每次 merge：合併前的左右子圖與 convex hull、畫出 hyperplane、擦除多餘線段後的結果。
- 讀取多組測資檔、輸出與讀取結果檔。
- 執行期只使用 Python 標準函式庫。

## 環境需求

- Python 3.14 與 Tk 8.6（建議以 [Conda](https://docs.conda.io/) 依 `environment.yml` 建立）
- 測試另需 pytest、numpy、scipy；Windows 打包另需 PyInstaller

```sh
conda env create --prefix ./envs --file environment.yml
conda activate ./envs
```

## 執行

```sh
python main.py
```

| 操作 | 說明 |
|---|---|
| 點選畫布 | 新增整數座標點（600×600，y 軸向下） |
| Engine | 切換「改良 (DCEL)」或「Baseline」 |
| 載入測資檔／下一組 | 讀入輸入檔的第一組；每按一次「下一組」讀下一組，讀到點數 0 時停止 |
| Step by step | 每次 merge 分三段：合併前、畫出 hyperplane、擦除後 |
| Run | 直接執行到結束；執行中可按 Clear 中止 |
| Clear | 清除點與建構狀態 |
| 儲存輸出檔 | 建構完成後輸出結果 |
| 載入輸出檔（顯示） | 直接畫出結果檔，不重新計算 |

在 Linux 下需要可用的顯示環境（例如 WSLg 的 `DISPLAY=:0`）。

## 檔案格式

**輸入檔**：每組第一行為點數 n，接著 n 行 `x y`（0～600 的整數）。`#` 開頭的行為註解，空行忽略；n = 0 代表結束。

```text
3
100 100
300 200
200 400
0
```

**輸出檔**：

- `P x y`：輸入點，依 x、y 排序。
- `E x1 y1 x2 y2`：Voronoi edge 截斷到 [0, 600]² 的線段，座標取 floor；每條線段 x1 ≤ x2（x 相同時 y1 ≤ y2），線段之間依座標排序。
  首尾相接的共線線段會合併成一條。

範例見 `data/official/`。

## 測試

```sh
python -m pytest -q              # 完整測試（略過耗時的 slow 測試）
python -m pytest -q --run-slow   # 包含 slow 測試
DISPLAY=:0 python -m pytest -q tests/gui   # 包含需要視窗的 GUI 測試
```

測試以 `fractions` 精確參考解與 scipy 比對結果，並逐事件比較兩個 engine。
`tests/gui/test_*_e2e_windows.py` 只在 Windows 執行。

## Windows 打包

在 Windows 的 repo 根目錄執行：

```bat
packaging\build.bat
```

以 PyInstaller 產生 onedir 執行檔與可直接發佈的資料夾及 zip，輸出在 repo 上一層的 `Voronoi-Algorithm-dist\`
（可用環境變數 `VORONOI_DIST_DIR` 指定）。打包後的程式可執行自我檢查：

```bat
VoronoiDiagram.exe --selftest selftest.txt
```

最後一行為 `SELFTEST PASS` 或 `SELFTEST FAIL: <原因>`。

## 專案結構

```text
main.py              程式進入點（--selftest 為自我檢查）
voronoi/
  model.py           資料型別（Edge、VoronoiDiagram、merge 事件）
  geometry.py        向量與平分線運算
  exact.py           整數精確謂詞
  hull.py            convex hull 與 bridge
  clip.py            畫布截斷與輸出線段合併
  io_formats.py      輸入檔與輸出檔讀寫
  engines/
    baseline.py      Baseline engine
    dcel.py          DCEL engine（_dcel_*.py 為其內部模組）
gui/
  controller.py      介面狀態與操作（不依賴 tkinter）
  app.py             tkinter 介面
  theme.py           顏色與版面常數
tests/               單元、比對與 GUI 測試
data/
  official/          課程提供的輸入與輸出範例（不在 MIT 授權範圍內）
  custom/            退化情況與隨機測資
  phase2/            DCEL engine 的具名測資
packaging/           PyInstaller 設定與打包腳本
```

## 程式介面

```python
from voronoi.engines import dcel
from voronoi.io_formats import build_output, serialize_output

result = dcel.construct([(100, 100), (300, 200), (200, 400)])
print(serialize_output(build_output(result.diagram)), end="")
```

```text
P 100 100
P 200 400
P 300 200
E 0 300 150 250
E 150 250 275 0
E 150 250 600 475
```

`iter_construct(points)` 回傳 generator，每次 merge 前後分別產生 `BeforeMerge`、`AfterMerge` 事件，結束時回傳 `VoronoiResult`；
`construct(points)` 直接回傳結果。兩個 engine 的介面相同。

## 授權

以 [MIT License](LICENSE) 釋出。Copyright (c) 2026 [NitanCos](https://github.com/NitanCos)。

`data/official/` 內的檔案（輸入與輸出範例）由課程提供，不在本授權範圍內。
