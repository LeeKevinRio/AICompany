# 官方除權息獨立重現交件（RC-2212 條件 2）

- 審查者：qa-automation
- 日期：2026-12-25
- 轉存：coordinator，逐字轉存 subagent 最終回報

---

## 測試摘要
RC-2212 條件 2 的獨立重現已完成，結果**一致**。本次沒有新增或修改任何測試或程式碼。

- 重跑 CSV 的 sha256 是 `18dedf8670e89999cbe315997fc28178a3c89f0947e5810faaf1fbad4bf17115`，與 `events_csv.sha256` 相同。
- 與 repo 內 `official_factors.csv` 做 `cmp`，結束碼 0（兩檔各 56 行）。
- parser sha256 等於 `3bac2dd6…e3a2`；11 個原始檔的 sha256 與 `raw_files` 逐一相同。
- parser 結束碼 0；0050 有 21 筆、2330 有 34 筆，事件類型都是「息」。

## 覆蓋率
不適用（沒有跑測試）。

## 執行結果
在新建目錄 `/tmp/claude-0/-home-user-AICompany/3f76d891-50d3-55e1-b39d-925b8a90241a/scratchpad/repro-e/` 內，對複製的檔案執行：

`python3 -I parse_twt49u.py --raw-dir raw --out repro_official_factors.csv`

其餘複製、雜湊與比對指令逐字寫在重現紀錄裡。

唯一寫入的 repo 檔：
`/home/user/AICompany/work/research/2026-12-16-預測準確度盤點/data/raw/official/repro_e_qa-automation.md`

沒有連網、沒有跑 replay_eval、沒有 commit 或 push。

## 缺口與注意事項
- 本次只證明這版 parser 對這些原始檔會產生這份 CSV。解析邏輯是否正確、原始檔是否確實來自證交所，都不在本次範圍；不可引用為「已獨立驗證官方資料」（RC-2212 條件 5）。
- `official_provenance.yaml` 在我執行期間出現未 commit 的修改，不是我改的。diff 只動了檔頭註解一行和 `review` 區塊（回填 (e) 審查紀錄，conclusion 為 PASS），`raw_files`、`events_csv`、`parser` 與 HEAD 相同。`review` 區塊我沒有查核。
- 工作區另有一個未追蹤檔 `work/reviews/2026-12-25-官方除權息逐標的抽查-qa.md`，不是我產生的，我沒有讀。
