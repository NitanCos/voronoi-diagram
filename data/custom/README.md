# 自製測資（Phase 1B-1）

格式與官方 `vd_testdata.in` 相同：`n` 後接 `n` 行 `x y`，`#` 為註解，檔尾 `0`。
每組前以 `# case: <id>` 標記名稱，接著以 `# 用途：`／`# 來源：` 說明；
`tests/support/fixtures.py` 以 `voronoi.io_formats.parse_input` 解析，與官方檔讀取路徑相同。
核心演算法不得取自外部實作；scipy 僅作測試 oracle。

**1B-2 起凍結**：本目錄與 `tests/` 未經學生核准不得修改。

| 檔案 | 組數 | 內容 |
|---|---:|---|
| `astra_review.in` | 14 | `PHASE1B_SPEC_REVIEW_ASTRA.md`「建議新增的測試 fixture」表全部點集（sample_b 另檔；空輸入以程式測試） |
| `r03_numerics.in` | 10 | `PHASE1B_R03_NUMERICS_ASTRA.md` 提出的點集：投影超界、近共線、N／D 極值、角點、25 點網格 |
| `degenerate.in` | 17 | 原規格第 8.6 項：水平／垂直／斜線共線、重複點、相同 x、共圓（含 28 點同圓）、手算小案例 |
| `official_commented.in` | 3 | 官方檔中被註解掉的組別：單點、雙點水平、雙點垂直 |
| `amendments.in` | 7 | AMENDMENTS 專屬補充：A-01 多次換線、A-02 拉伸版雙命中、A-03 代表點刪除與整數 vertex floor、A-05 重複點 |
| `dihedral_variants.in` | 63 | 9 個基礎案例 × 7 種鏡射／旋轉／轉置；暴露只在單一方向成立的符號錯誤 |
| `random_exact.in` | 33 | 原規格第 8.7 項：n ∈ {4,5,8,16,30}（各 6 組）與 50（3 組），混入重複與共線點，固定 seed |
| `random_scipy.in` | 5 | 一般位置隨機 n=50（3 組）、200（2 組），供 scipy 輔助比對 |
| `sample_b_points.in` | 1 | 官方 `sample_b.txt` 的 121 個 P 點 |

`dihedral_variants.in`、`random_*.in` 由 `tests/support/fixtures.py` 的函式產生；
`tests/test_custom_fixtures.py` 會以相同 seed／變換重新產生並逐點比對，確保來源可重現。
輸入值域錯誤（非整數、非有限、超出 [0,600]）無法以此整數格式表示，於 `tests/phase1b` 以程式測試。
