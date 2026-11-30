# 官方測資與範例

下載日期：2026-10-15。來源基底：
<https://nsysucbyang.github.io/my-site/course/algo/>。
四個檔案以 `curl --fail --location --silent --show-error` 下載並保持原始位元組；
不要修改空白、換行或補最後一行換行。`.gitattributes` 禁止 Git 換行轉換。
來源屬課程官方資料，非本專案原創程式碼；沒有下載任何 Voronoi 實作。

| 檔名（亦為來源 URL 最後一段） | SHA-256 |
|---|---|
| `vd_testdata.in` | `ee35adcae68eb624244dfd429110a59212c0edd19517cbea358e2ed1146bf27d` |
| `vd_testdata_pure.in` | `5b66c78f6bb5aac1a48af8c46e5f0d70acad9bec649d5e5e22c63da30a352983` |
| `sample_a.txt` | `816dbb1caaefbfe7d746c5cdf04b294733c2da0dae80fe459c2e42ecc43d5ef0` |
| `sample_b.txt` | `cb6728b1dfcd3fd56dcca0049a02eac73e2ddc8988b0a096c98f5996cefbaaae` |

## 檢查結果與限制

- 兩份 `.in` 的有效測資各 20 組；含註解檔在 `0` 後還有四行干擾資料，
  pure 檔在 `0` 後沒有干擾資料。
- 有效點數依序為 `2,2,3,3,3,3,3,3,3,4,4,4,4,4,5,5,5,6,12,15`。
- 網頁 `vd_testdata.htm` 的範例不同，含下載檔沒有的案例。
- `sample_a.txt` 第 1、8 行含尾端空白，CRLF，最後一行沒有換行。
- `sample_b.txt` 為 121 個格狀點、20 條跨畫布直線。
- Phase 1A 已驗證兩份輸入的 parser、0 後停止，並以手工 VD／區間驗證
  sample_a／sample_b 輸出管線；**尚未實作或驗收建構演算法**。
  演算法輸出比對留待 Phase 1B，政策與注意事項見 `docs/DESIGN.md`。
