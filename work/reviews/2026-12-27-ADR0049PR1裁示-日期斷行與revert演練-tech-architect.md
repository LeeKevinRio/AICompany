# ADR-0049 PR-1 裁示：日期斷行、qa low 項、revert 演練

- 審查者／交件者：tech-architect
- 日期：2026-12-27
- 轉存：coordinator，逐字轉存 subagent 最終回報

---

# ADR-0049 PR-1 裁示：日期斷行、qa low 項、revert 演練（tech-architect，2026-12-27）

## 評估摘要
1. **日期斷行：採甲，本 PR 不改，另記追蹤。** 任務單第 4 節「前端產品碼零 diff」維持。技術上可以套 `withNoBreakDates`，追蹤項的範圍已在下面定好，落地時不必重裁設計。
2. **qa low 項**：(a) 合併前修；(b) 階段二；(c) 判定來源不處理，「插入時就計數」那一項階段二處理。
3. **revert 演練**：步驟見第三節。dev-lead 的手動回滾只驗了資料相容，不能代替演練。

我只讀檔，沒有執行指令。標「待查」的由執行者確認。本裁示不需要新 ADR。

## 一、日期斷行

### 讀碼事實（`app/lib/noBreakDates.tsx`）
- 辨識式是 `/(?<!\d)\d{4}-\d{2}-\d{2}(?!\d)/g`，只認格式，不驗日期是否合法，也不看前後文字。
- 它只把命中的字包進 `<span className="whitespace-nowrap">`，不增、不刪、不調換字元。沒有日期就原樣回傳字串。
- 已用在 `CashFloorGapNotice`、`DirectiveLedger` 的逐列註記、`PendingExitBlock`、`PositionSnapshotTable`。
- **不算「前端解析字面」**。該原則禁止的是依內容決定顯示什麼、順序或判斷；這裡只影響換行，換字面也不會失效。

### 方案比較
| 方案 | 優點 | 缺點 | 風險 |
|---|---|---|---|
| 甲：另記追蹤（採用） | 驗收中的 `cf834914` 畫面證據不失效；PR-1 維持只有後端產品碼，撤回單純 | CEO 用窄螢幕時，暫時會看到日期拆成兩行 | 低：字元完整、順序不變，不會讀成另一個日期 |
| 乙：本 PR 開例外 | 上線即改善，程式只有幾行 | 前端要重跑測試與 build、重截圖、qa 再審；撤回時連排版一起退 | 低至中：擴大金額修正 PR 的範圍，延後合併 |

### 理由
- `warnings` 與 `rule_summary` 的渲染方式本來就如此，不是 PR-1 改壞的。PR-1 只是讓句子變長，日期較常落在行尾。
- PR-1 修的是買進超額（RC-1907），不應為排版延後。
- 每一列的預定執行日另有獨立短欄位（`DirectiveLedger.tsx:55-59`）。我判斷它不易斷行，但 frontend-engineer 沒有單獨列出量測，**請 qa-e2e 在 360／375／390px 看一眼**。

### 改判條件
有下列任一情況就停下回 TA，改走乙：
- 實機看到日期缺字、被裁切或重疊。
- 上述獨立欄位的預定執行日也斷行。
- 風控認定斷行會造成誤讀。

qa-e2e 對單純斷行記「已知、不擋」。

### 追蹤項（請 coordinator 編號登記）
> **排程台長句的 ISO 日期在窄螢幕斷行**｜負責：frontend-engineer｜P2｜時點：CEO 回報 PR-1 更新完成後的第一個前端 PR（在那之前受第 7 節第 8 點限制，不得推送）
> - 只在四處把字串改成 `withNoBreakDates(...)`：
>   - `app/playbook/page.tsx` 的 `warnings`（:190）
>   - `DirectiveLedger.tsx` 的 `directive.rule_summary`（:53）
>   - `ExitReceiptBanner.tsx` 的 `warning`（:47）
>   - `SettlementPanel.tsx` 的 `warning`（:21）
> - `RuleSetConfirmPanel.tsx:99` 不套，它是規則說明，不是下單日期。日後若含日期再評估。
> - 不得動：`noBreakDates.tsx`、`visibleWarnings`、`splitDirectiveLine`、class、順序、API 型別、任何字面。
> - 測試：
>   - 四處各一案，含兩個日期的 sentinel；全文 `textContent` 不變，每個日期各在一個 `whitespace-nowrap` span 內。
>   - 沒有日期的字串輸出不變。
>   - `LongSentences.test.ts` 照舊通過，段落本身與祖先仍不得有 `whitespace-nowrap`。
> - 驗收：屬完整驗收範圍，qa-reviewer 加 qa-e2e（360／375／390／1440px）。

### 任務單第 4 節補登
> - 2026-12-27 TA 裁示：`warnings` 與 `rule_summary` 的 ISO 日期在窄螢幕會從連字號換行，字元沒有缺少。本 PR 不處理，產品碼零 diff 維持；另記追蹤，等 CEO 回報 PR-1 更新完成後再做。qa-e2e 看到單純換行時記為已知；看到缺字、裁切、重疊，或帳冊列獨立欄位的預定執行日換行時，停下回 TA。

## 二、qa low 項
| 項 | 裁定 | 理由與做法 |
|---|---|---|
| (a) `test_playbook_cash_floor_reserve.py:171` 恆真斷言 | **合併前修** | 註解宣稱驗了「兩張都以最高價成交仍守住三成」，實際沒有驗到任何輸出。做法見下 |
| (b) `commit.cash_floor is None` 的退路 | **階段二** | 正式路徑在 `evaluate_today` 就會拋錯，走不到。改必填要動產品碼與多個既有測試的建構方式，會讓後端審查與實機證據重來。目前另有走 `evaluate_today` 的端到端案（同檔 :230）與 T-27 補上 |
| (c) T-12 部分類別取自被測輸出 | **判定來源不處理** | ADR T-12 明訂 T_k 取自 `cash_floor`；預算式與預留集合已在測試內獨立重寫，另有 T-13、T-25、T-27 |
| (c-2) 「只缺 limit_low」等在插入時就計數（:298-321） | **階段二** | 改成「之後至少有一次 commit 讀到該列」才計數。它只影響覆蓋統計，不影響逐次斷言 |

**(a) 做法**
- 週五評估後重新讀 `buys(_db(desk))`，用讀回的實際股數計算，斷言 `1,000,000 − 總股數 × 102 ≥ 30% × 1,000,000`。
- 其他斷言不動。
- 若因週五另有新列而不成立，**停下回 TA**，不得放寬或改期望值。

**(a) 執行約束**
- 等 qa-automation 代跑結束才動該 worktree。
- 只改這一個檔案，單獨一個 `test:` commit。
- 附上 `git diff cf834914 HEAD --stat -- apps/stock-desk`，證明只有該測試檔。這樣產品碼沒變，實機證據仍有效。
- qa-reviewer 只需複核這個 diff；CI 跑全套。

**(b) 階段二驗收**
- `EvaluationCommit.cash_floor` 必填，兩處退路刪除。
- round-trip 測試提供真實的鎖內結果。
- 故意保留預覽句時，測試要轉紅。
- 同時清掉 `same_day_warnings` 未使用的 `portfolio` 參數。

## 三、revert 演練（第 7 節第 8 點）

### 和 dev-lead 已做驗證的差別
| | 已做的手動回滾 | 正式演練 |
|---|---|---|
| 驗什麼 | 舊程式能讀新版寫入的 DB | Git 能否乾淨撤回，撤回後的整個 repo 是否正確 |
| 對象 | `git archive` 取出的 `e78f35dc`，新版為 `428c5a99` | 最終 PR HEAD 先合併、再 revert 的結果 |
| 沒涵蓋 | 合併與衝突、測試、前端、`428c5a99` 之後的 commit | 由步驟 1～6 補齊 |

已做的結果可當佐證，但要在最終 HEAD 重跑一次（步驟 5）。

### 時點
在 (a) 修完、PR HEAD 定案後做。之後 PR HEAD 或產品線的 `apps/stock-desk/` 有任何變動就重做；只動 `docs/`、`work/` 則不必。

### 步驟（dev-lead 執行，用獨立的拋棄式 worktree，全程不 push）
1. **記錄起點**
   - `git fetch origin`
   - `BASE=$(git rev-parse origin/product/stock-desk)`
   - `HEAD_PR=$(git rev-parse origin/feat/adr0049-stage1)`
   - `git worktree add --detach <暫存路徑> "$BASE"`，進入後 `git switch -c drill/adr0049-revert`
   - 用 `git ls-tree -r --name-only "$BASE" -- apps/stock-desk/backend/scripts/adr0049_inventory` 確認 PR-0 盤點工具已在 BASE。沒有就停下。
2. **模擬合併**：方式要和正式合併相同，由 coordinator 先書面確認（待查）。
   - merge commit：`git merge --no-ff "$HEAD_PR"`。
   - 記錄 `MERGE=$(git rev-parse HEAD)`。有衝突就停下。
3. **撤回**
   - merge commit：`git revert -m 1 --no-edit "$MERGE"`。
   - 若正式採 squash：步驟 2 改為 `git merge --squash "$HEAD_PR"` 後 commit，這裡用 `git revert --no-edit "$MERGE"`，不加 `-m`。
   - 有衝突就停下回 TA，不得手動解掉後算通過。
4. **比對內容**
   - `git diff --exit-code "$BASE" HEAD -- apps/stock-desk .github`：**必須沒有輸出、exit 0**。這是主要判準，也證明計算與 B-1、B-2、B-3 舊句一起回來。
   - `git diff --name-status "$MERGE" HEAD -- docs work`：列出會被一起撤掉的文件。正式撤回時審查紀錄與任務單要保留，用 `git restore --source="$MERGE" --staged --worktree -- <列出的路徑>` 還原後另做一個 commit。演練也做一次，做完重跑上一條比對。
5. **資料相容**（拋棄式檔案 DB，不碰 CEO 帳冊）
   - 用 `$MERGE` 的程式寫入：待成交買單、已結算買單、無批次號買單、缺限價帶買單，以及現金為負的情境。
   - 記錄 `.schema` 與各表筆數，再用撤回後的程式開同一個檔案。
   - 確認：能啟動、`/today` 與 `/rule-set` 回 200、能結算、能評估下一個交易日；schema 不變；原有指令列沒有被刪。
   - 確認畫面資料是舊句，沒有 B-1′、B-2′ 或新 `IRON1`。當日已寫入的列保留新版內容屬正常。
6. **檢查**（在撤回後的 HEAD，和 CI 相同）
   - backend：`uv sync --frozen`、`uv run ruff check .`、`uv run ruff format --check .`、`uv run mypy app tests scripts/replay_eval`、`uv run pytest --cov=app --cov-report=term-missing --cov-fail-under=90`
   - frontend：`npm ci`、`npm run typecheck`、`npm test`、`npm run build`
   - `apps/stock-desk`：`docker compose config`，以及 `.github/workflows/stock-desk.yml` 的 Shared database guard 指令。環境沒有 docker 就註明未跑，不得寫成通過。
7. **收尾**：交出證據後才刪拋棄式 worktree 與分支。

### qa-reviewer 要看的輸出
- `BASE`、`HEAD_PR`、`MERGE`、`REVERT` 四個完整 SHA，以及 coordinator 確認的合併方式。
- 合併與 revert 的原始輸出，沒有 `CONFLICT`。
- 步驟 4 第一條的指令、空輸出與 exit code；文件還原清單。
- 步驟 5 前後的 schema、筆數、結算現金、兩個 API 的擷取。
- 步驟 6 每項的原始結尾與 exit code，不能只有轉述。撤回後測試數會比 PR-1 少，屬正常，應與 BASE 相同。
- 結論落檔 `work/reviews/`，寫明「演練通過」或缺哪一項。

### 撤回後版本與 CEO 上次版本的資料格式確認
要分開看兩件事：
- **PR-1 寫過的 DB → 撤回後版本**：由步驟 5 證明。
- **CEO 上次版本 → 撤回後版本**：
  1. 確定 `CEO_LAST`，優先用 CEO 回報的 commit。沒有的話，用第 7 節第 4 點「那次啟動晚於 PR-0 合併」，以 PR-0 的合併 commit 當最舊的可能版本，並註明是推定。
  2. 跑 `git diff "$CEO_LAST" "$REVERT" -- apps/stock-desk/backend/app`，檢查：
     - `CREATE TABLE`、`ALTER TABLE`、`_SCHEMA`、`_MIGRATIONS`、`add_missing_columns`、`SCHEMA_VERSION`、`settings/migrations.py`
     - 寫入 DB 的 JSON 與狀態值，包括 `RuleParams` 欄位、`playbook_state` 的 key、指令與批次的 `status`

     只搜 `CREATE TABLE` 不夠，JSON 或狀態值改變也算資料格式調整。
  3. 結論三選一，寫進交件紀錄：
     - 「沒有調整」：附 diff 依據。
     - 「有調整」：逐項列出，並說明啟動時是否自動升級。
     - 「無法確定」：**按有調整處理**。
  4. 有調整或無法確定時，發通知乙之前先確認 CEO 手上有可用備份。發通知乙前要用當時的實際 SHA 再查一次。

### 正式撤回時的提醒
- `review-record` 會要求 revert PR 自己新增或更新一份含 `結論:PASS` 的 `work/reviews/*.md`，**演練紀錄不能代替**。建議先備好審查派工單。
- CI 三項綠燈才可合併。
- 日後要重新上線 PR-1，須先 revert 那個 revert，或另開新 commit；直接再合併同一分支不會帶回已撤回的內容。

## 對實作的約束（可逐條檢查）
1. PR-1 最終 HEAD 對 `e78f35dc`，`frontend/` 只有測試檔差異。
2. `cf834914` 之後，`apps/stock-desk` 只允許 `test_playbook_cash_floor_reserve.py` 變動。
3. 演練第 4 步對 BASE 的比對為空，且使用最終 PR HEAD。
4. 演練分支不 push、不合併；演練不使用 CEO 的 DB。
5. 日期追蹤項、(b)、(c-2) 都已登記，才算處理完。

## 交接順序
1. coordinator：補登任務單第 4 節、登記追蹤項、書面確認正式合併方式。
2. qa-automation 代跑結束後，dev-lead 修 (a)，qa-reviewer 複核該 diff。
3. HEAD 定案後，dev-lead 做演練，qa-reviewer 看輸出並落檔。
4. qa-e2e 依第一節核對預定執行日欄位。
