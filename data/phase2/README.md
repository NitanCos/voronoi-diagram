# Phase 2 自製測資（Phase 2B）

格式與 `data/custom` 相同：`n` 後接 `n` 行 `x y`，`#` 為註解，檔尾 `0`。
每組前以 `# case: <id>` 標記名稱，接著以 `# 用途：`／`# 來源：` 說明；
`tests/phase2/fixtures.py` 以 `voronoi.io_formats.parse_input` 解析。核心演算法不得取自外部實作。

**2B 完成後凍結**：本目錄與 `tests/phase2/` 未經學生核准不得修改。

| 檔案 | 組數 | 內容 |
|---|---:|---|
| `named.in` | 30 | 規格 v1.2 §13.1 的具名 fixture（`output-exact-grouping` 留到 2D），另加 `edge-entry-next-live-edge`（白箱故障注入用） |

- 每組宣稱的構型（例如 vertex-entry 的事件點確實是 child 頂點且 owner 確實改變）由
  `tests/phase2/test_named_fixtures.py` 以 baseline 公開事件加精確參考解確認。
- `high-degree-paused-owner-k{4,16,100}` 由 `tests/phase2/fixtures.py` 的 `high_degree_points` 產生，
  重現性由測試逐字比對；其餘 k 與 §13.2 的對抗性輸入（近共線條帶、3×3 格點子集、兩／三直列、
  大型混合隨機、seed 205 的 triple）只由程式以固定 seed 產生，不另存檔。
- 高度數構造的左列 y 只有 101 個整數值，所以 `k≤101`、`m≤204`；規格 §13.2「m 最多約 2000」為已知勘誤，
  m≈2000 的規模改由兩直列、三直列與近共線條帶產生器負責（學生決定，2026-10-19）。
- `live-ring-two-to-one-to-zero` 是白箱測試（經 `voronoi.engines._dcel_probe`），沒有對應的點集；
  黑箱部分由 `fi-live-self-loop-entry` 與 `vertex-entry-both-sides-same-event` 覆蓋。
