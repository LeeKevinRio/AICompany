# Phase 1 第一次官方執行：送風控審查紀錄（coordinator，2026-12-25）

## 執行
- run1：`run1/`（not_reviewed，結束碼 0）；run2：`run2-reviewed/`（reviewed、1 位審查者、未加 --review-rerun，結束碼 0）。兩次皆於 `33c09b93` 乾淨工作樹執行（run2 以主工作目錄 detach 到 `33c09b93` 執行，依 qa M-1 做法 (a)）。
- 逐葉比對：result.json 5,924 葉，差異 6 葉＝`manifest/review/reviewed`、`manifest/review/reviewers`、`manifest/run_started_utc`、`manifest/runtime_seconds`，以及 `per_symbol/0050/corporate_actions[16]`（2025-06-18 分割列）的 `implied_dividend`、`raw_ret`——兩次皆為 NaN（比對時 NaN≠NaN 造成的假差異，值相同）。manifest.json 778 葉，差異 4 葉皆為審查欄位與執行時間。factors／cards CSV 逐檔 `cmp` 相同。summary.md 只有審查狀態子句不同。
- 資料宣告：`work/research/2026-12-25-Phase1資料宣告-coordinator.md`（qa 核對 manifest `raw_files_sha256` 與宣告清單 425 列相符）。

## RC-2220 條件 1 對應欄位（與追蹤清單該列逐字相同）
manifest commit＝`33c09b938b31138ebb1998c8243598781536aa32`；範本 sha256＝`6d28485facd2084429565418ed25e6a7d9bad4dd03d66c72b69dad403ecc9865`；parse_twt49u.py sha256＝`3bac2dd67e3197b1767e31fa8a25c2a2a7a07463e9198ccee98699f2a11de3a2`；events_csv sha256＝`18dedf8670e89999cbe315997fc28178a3c89f0947e5810faaf1fbad4bf17115`；獨立重現＝`work/research/2026-12-16-預測準確度盤點/data/raw/official/repro_e_qa-automation.md`；逐標的抽查＝`work/reviews/2026-12-25-官方除權息逐標的抽查-qa.md`；風控 APPROVE 編號＝RC-2240；預定轉出日＝2026-12-25

## 附件
- summary 原文：`run2-reviewed/summary.md`（run1 版僅審查狀態不同）
- 擬轉 CEO 完整文字（三塊，逐字組合）：`擬轉CEO全文.md`
- RC-2212 條件 1：`work/reviews/2026-12-25-官方除權息解析程式e審查紀錄-qa.md`（Verdict 前揭露單一審查者）；條件 2：獨立重現（上列）；條件 3：抽查（上列）
- RC-2233 核對：`RC2233核對-coordinator.md`
- qa run1 審查：`work/reviews/2026-12-25-Phase1官方run1審查-qa.md`（PASS，BLOCKING=false；L-1～L-4 low）
- 執行計畫：`work/research/2026-12-25-第一次官方執行計畫-quant.md`

## 成本揭露（計畫第 6 節，RC-2236）
- 一般股票證交稅 0.3%：已依證券交易稅條例第 2 條查證。ETF 0.1%：部分查證（「ETF 歸入第 2 款」由條文推得，財政部函釋未查）。
- 手續費 0.1425%：採法定上限口徑，法源未查到（不在全國法規資料庫，證交所網站因封鎖未查）。
- 未計：券商折扣、每筆最低手續費、股利二代健保補充保費。`costs.yaml` 未改、`verified_on` 皆空白。
- 查證交件：`work/reviews/2026-12-16-交易成本費率查證交件-data-engineer.md`、`work/reviews/2026-12-17-交易成本費率補查證交件-data-engineer.md`。

## RC-2235 揭露
S6 敏感度與閘門 V8 的 B 端使用近似因子（mkt_approx），用途分別為描述與閘門自我檢查；不進摘要、不參與類別判定；S6 數值、B_approx 卡片、V8 明細不出現在任何給 CEO 的文字。

## 其他
- Codex 執行前確認仍不可用（`command -v codex` 無結果）。
- 執行期間未寫入 raw 目錄；2882 補抓已暫停。
- 至風控 APPROVE 前，給 CEO 只報狀態（RC-2214 第 1 項）。
