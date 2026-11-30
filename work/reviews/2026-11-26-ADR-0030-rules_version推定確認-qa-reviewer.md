# ADR-0030 rules_version 推定確認（RC-910 第 27 項）

- 審查者：qa-reviewer
- 日期：2026-11-26
- 轉存：coordinator，逐字轉存 subagent 最終回報

---

## 本次結論
推定成立。ADR-0030 內全部三處 `rules_version`（第 143、151、212 行），以及 forecast 程式碼裡的每一處 `rules_version`，指的都是 outlook 規則檔（`h3.yaml`、`h5.yaml`）的版本。沒有任何一處指向 advice 的 `default.yaml`。

ADR-δ 在 advice 引擎新增「判定不是 usable 時改成 `insufficient_data`」的閘門，而且不升 advice 的 `rules_version`。這不會讓預測紀錄帳失去可比性，因為帳完全不讀 advice 的規則版本。不過有一處需要補寫：forecast 對 `app.advice.banned_phrases` 有 import 依賴。

## 發現
1. ADR-0030 的 `rules_version` 共三處（Grep 只命中這三行）。
   - 第 143 行：`forecast_record` 的版本欄位，與 `definition_version`、`rules_sha256` 並列。
   - 第 151 行：`forecast_claim_registry` 的欄位，同列還有 `rules_sha256`、`rules_logic_sha256`、`rules_bytes`。這些欄位存的是規則檔位元組與雜湊。
   - 第 212 行：D-7 第 5 點，管線驗收輸出的「本次使用候選規則 {rules_version}」。
   - 第 191 行寫明大盤 h3、h5 規則登記於 `PUBLISHED_RULESETS`。第 124 與 136 行的 `code_digest` 範圍是 `app/forecast`、`app/outlook`、`app/dirdef`、`app/data/session_calendar.py`，不含 `app/advice`。

2. 程式碼的取值路徑，檔案是 `apps/stock-desk/backend/app/forecast/definitions.py`。
   - 第 14～16 行與第 79、102 行：規則檔固定是 `app/outlook/rules/h{3|5}.yaml`，由 `RULES_DIR` 和 `rules_path(horizon)` 決定。
   - 第 150～166 行：`get_ruleset(rules_version)` 以 `PUBLISHED_RULESETS`（來自 `app.dirdef.registry`）查出 entry，再讀該 entry 的 horizon 對應檔案，並核對 `entry.rules_sha256`。
   - `claims.py` 第 6 行：`claim_id` 的格式是 `{scope_kind}|h{h}|{rules_version}|{definition_version}|{kind}`，所以 `rules_version` 是 claim 身分的一部分。
   - `claims.py` 第 231～233 行與 `recorder.py` 第 440～441 行：記錄時用 `claim.rules_version` 去查 `get_ruleset`，沒有走 advice 路徑。
   - `schema.py` 第 183、202、219 行與 `store.py`：`rules_version` 是登記表與紀錄的欄位，claim_id 與它在 schema 層有一致性檢查。
   - `app/forecast` 下 Grep `default.yaml`、`advice` 的結果，只有 `definitions.py` 第 63 行一處 import：`from app.advice.banned_phrases import BANNED_PHRASES`（註解第 19～22 行稱它是不 import 其他 `app.advice` 或 `app.api` 模組的 leaf module）。這是禁詞清單，不是 advice 的規則版本。

## 驗證
- 讀了 ADR-0030 第 120～230 行，並對該檔 Grep `rules_version`。
- Grep 了 `apps/stock-desk/backend/app/forecast` 目錄，並讀了 `definitions.py` 前 240 行。
- 沒有讀 `h3.yaml`、`h5.yaml`、`apps/stock-desk/backend/app/advice/rules/default.yaml` 的內容，也沒有讀 `PUBLISHED_RULESETS` 的實際登記值。「`rules_version` 對應 h3、h5」是依 `definitions.py` 的程式邏輯與 docstring 判斷。
- 沒有檢查 advice 引擎端的程式。「advice 不寫入預測紀錄帳」是依 forecast 端沒有 advice 規則依賴推得，不是直接檢查 advice 端得到的。
- 沒有執行任何指令，沒有寫檔，沒有讀 `.env*` 或 `data/`。

## 對可比性的判斷
- 紀錄帳 claim 的可比性由 `rules_version`、`rules_sha256`、`definition_version` 與 `code_digest` 把關。
- D-5 第 6 點的跨 commit 不變式只重算紀錄，不重算 advice：`code_digest` 與前次不同時，重算各 claim 既有紀錄，不一致就記 `gate_closed`。
- ADR-δ 只改 advice 引擎的判定閘門與輸出，不碰 `app/outlook/rules/*.yaml`、`app/dirdef`、`app/forecast`。所以不改 `rules_sha256`、`code_digest`，也不觸發 `gate_closed`。
- advice 的 `rules_version` 不升，與預測帳無關。這是 advice 自己的版本標示問題，應由 ADR-δ 另行處理。

## 下一步
1. 風控 RC-910 第 27 項可以據此確認：ADR-0030 的 `rules_version` 與 advice `default.yaml` 無關。
2. 建議 ADR-δ 補一句邊界宣告：
   - 本變更不觸及 `app/forecast`、`app/outlook`、`app/dirdef` 與 `rules/h3.yaml`、`h5.yaml`。
   - 預測帳的 `rules_version` 與 advice 的 `rules_version` 是兩個獨立命名空間，不互相引用。
3. 需要留意的風險：`app/forecast/definitions.py` 依賴 `app.advice.banned_phrases`。ADR-δ 若改動這個模組的禁詞內容，會影響 forecast 的登記掃描與渲染前掃描，不是只影響 advice。
   - 建議 ADR-δ 明寫「不修改 `banned_phrases`」，或改動時另走 ADR-0030 的流程。
   - `banned_phrases.py` 是否因 ADR-δ 異動，要在實作審查時用 staged diff 逐檔核對，這次沒有查。
4. 風控若要更強的保證，可請 qa-reviewer 在 ADR-δ 實作 PR 審查時核對：該 PR 的 diff 不含 `app/forecast/**`、`app/outlook/**`、`app/dirdef/**`。

相關檔案：
- /home/user/AICompany/docs/adr/0030-stock-desk-預測紀錄帳核心-最小記錄器.md
- /home/user/AICompany/apps/stock-desk/backend/app/forecast/definitions.py
- /home/user/AICompany/apps/stock-desk/backend/app/forecast/claims.py
- /home/user/AICompany/apps/stock-desk/backend/app/forecast/recorder.py
- /home/user/AICompany/apps/stock-desk/backend/app/forecast/schema.py
