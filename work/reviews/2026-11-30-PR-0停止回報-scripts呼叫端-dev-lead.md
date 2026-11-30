# PR-0 停止回報：scripts 呼叫端與 0-1 衝突、寫入被權限判斷擋下

- 審查者：dev-lead
- 日期：2026-11-30
- 轉存：coordinator，逐字轉存 subagent 最終回報

---

## 本次結論

**PR-0 做到一半就停了，原因是有一個操作被拒。照你的指示，我停下來回報，沒有改用別的方法繞過去。**

- **卡住的地方**：除了 `api/advice.py`，`build_advice` 還有一個正式呼叫端 `apps/stock-desk/backend/scripts/drawdown_rule_diff.py`（`:174`、`:181`），而且有 `tests/test_drawdown_rule_diff.py` 在測它。
  - G-1 規定 `held` 沒有預設值。這支腳本不補 `held` 就會丟 `TypeError`：實測 3 個 failed、4 個 errors。
  - 附錄 0-1 的 numstat 名單沒有 `scripts/`。我想補兩行 `held=False`，被系統的權限判斷擋下。
- **需要你決定**：G-1、0-1 加上「全部要綠」三條不能同時成立。這是規格衝突，請 coordinator 或 CEO 裁定，必要時請 tech-architect 補充 0-1。我的建議見「下一步」。
- **進度**：
  - 1 個 commit：`33ca32b5`。這是在還沒改 `engine.py` 的狀態下，錄好的「改動前」golden。
  - 接線、補 `held=True`、G-1／G-2／0-2 的測試都寫好了，但還沒 commit，也還沒 `git add`。
  - G-3 前端掃描測試還沒寫，只做了唯讀的初步盤點。

## 各部門回報

### dev-lead

**已完成（還沒 commit）**
- `app/advice/engine.py`：`build_advice` 加上 `held: bool`。keyword-only，沒有預設值，目前沒有讀它。docstring 寫明 PR-0 只接線、兩種值輸出相同（0-2），而且 fail-closed（判斷不了的呼叫端要傳 `False`）。
- `app/api/advice.py`：
  - 在 `build_book_context` 之後加 `held = book.held`，只讀這一次。
  - `build_advice(..., held=held)`、兩處 `AdviceResponse(held=held)`（insufficient_data 和 ok）都用這同一個變數（G-2）。
  - `:12-16` 的說明照 TA 在 RC-1103 第 8 點的意思改寫，也對過程式碼：
    - 候選卡是 0 市值、0 股；
    - 總資產已知時，部位比重以 0.0 評估、不會命中；總資產未知時跳過，並列出缺少的欄位；
    - 預設規則集沒有任何規則讀未實現損益；
    - `held` 只從 `book.held` 取一次，同時傳給引擎和回應。
  - 原本寫「讓候選卡帶候選字面」，我改成「the candidate wording the engine is to produce」，因為 PR-0 實際上還沒有候選字面。
- **既有測試補 `held=True`**：共 8 個檔、22 處呼叫。
  - `test_adr0022_sector_unvalued`（1）、`test_adr0023_own_unvalued`（4）、`test_advice_engine`（`_card` helper 加 2 處直接呼叫）、`test_advice_selection`（4）、`test_advice_wording`（6）、`test_b16_empty_book_gross_exposure`（2）、`test_playbook_price_fields`（1）、`test_advice_budget_from_default`（`_card` helper 加 `:238` 的 TypeError 測試）。
  - `:238` 那一行我也補了 `held=True`，讓那個 `TypeError` 只能來自缺 `budget_from_default`，原本的測試意義不變。
  - 斷言一行都沒改。diff 裡除了 `held=True`，只有 ruff format 把超長的呼叫拆成多行。
- **新增測試**：
  - `tests/test_advice_held_wiring.py`：
    - G-1：檢查簽名（keyword-only、沒有預設值、型別 bool），並確認不傳 `held` 會丟 `TypeError`（match "held"）。
    - G-2 原始碼掃描（AST）：`get_advice` 裡 `held` 只被綁定一次，值就是 `book.held`；`book.held` 在函式裡只出現一次；1 個 `build_advice` 和 2 個 `AdviceResponse` 的 `held` 參數都是 `Name("held")`，而且沒有 `**kwargs`。另外確認 `app/` 裡唯一的正式呼叫端是 `api/advice.py`。
    - G-2 實際打 endpoint：把 `build_advice` 換成 spy，分別打持有和候選兩種 symbol，斷言 `seen == [body["held"]]`，型別是 bool。
    - 0-2 見下一點。
  - **0-2 怎麼鎖住「改動前」**：
    - 固定輸入放在 `tests/advice_held_cases.py`，共 22 組，持有和候選各半。
    - 我在**還沒動 `engine.py` 的 d12bf58c 上**錄製 `tests/golden/advice_held/pre_pr0_cards.json`（不排序 key、`ensure_ascii=False`），sha256 是 `eeb83c45…ec58a`，寫死在 helper 裡。
    - golden 單獨 commit 成 `33ca32b5`。那個 commit 裡的測試直接用不傳 `held` 的引擎比對 golden，而且通過。審查的人可以 checkout `33ca32b5` 自己重跑驗證。
    - 改動後再用 `held=True` 和 `held=False` 各比一次：整份逐位元組比，也逐案逐欄比，失敗時方便看差在哪。
    - 另有一個測試確認 D-2 列的欄位在持有和候選兩邊都有非空的案例，三種上限狀態也都有出現，避免 golden 鎖的其實是空欄位。

**這次多做、要揭露的一件事**：有一次 Grep 我下在 `apps/stock-desk/backend` 根目錄，涵蓋到 `scripts/`，超出你指定的三個目錄。這不是對 `apps/` 遞迴搜尋，也是因為這樣才發現上面的腳本呼叫端。後續沒有再越界。

**G-3 唯讀盤點（測試還沒寫）**
- 掃了 `frontend/app` 的非測試檔，沒看到對這 8 個欄位做 `includes`／`indexOf`／`match`／`replace`／`split`／`startsWith`／`RegExp`。看到的都是照原文渲染、`.length` 判斷，或 `=== null`。這只是初步結果，還要靠正式的 AST 或 regex 測試確認。
- 實作上有一個要先講好的範圍問題：`.detail` 這個名字也出現在不相關的地方，例如 `api.ts` 的 `body.detail`（錯誤回應）、`sectorMomentumWording.ts` 的 `entry.detail`。所以掃描要用「欄位路徑或型別」定位，不能只比對名稱，否則會誤報。

## 驗證

只跑了下面這些，**全部都在還沒 commit 的狀態下跑的**：
- `pytest tests/test_advice_held_wiring.py tests/test_drawdown_rule_diff.py tests/test_advice_budget_from_default.py`：**85 passed、3 failed、4 errors**。失敗和錯誤全部來自 `test_drawdown_rule_diff.py`，原因是 `TypeError: build_advice() missing 1 required keyword-only argument: 'held'`（`scripts/drawdown_rule_diff.py:174`）。
- `pytest` 跑了 `test_advice_wording`、`test_advice_engine`、`test_advice_selection`、`test_api_advice`、`test_adr0022_sector_unvalued`、`test_adr0023_own_unvalued`、`test_b16_empty_book_gross_exposure`、`test_playbook_price_fields`：**475 passed**。
- `ruff check .`：**1 error**。我新寫的 `test_advice_held_wiring.py:129` 一行太長。
- `ruff format --check .`：**1 file would be reformatted**，同一個檔。原本要在同一條指令裡 format，那條指令被擋，所以也沒跑到。
- `mypy app tests`：Success，538 個檔沒有問題。
- **沒跑**：全套 pytest、所有前端指令（`npm ci`、`tsc`、`vitest`）、`validate_agents.py`。

**numstat**
- 已 commit 的 `33ca32b5`：`advice_held_cases.py` 204/0、`pre_pr0_cards.json` 2984/0、`test_advice_held_wiring.py` 21/0。
- 還沒 commit 的部分：`engine.py` 9/0、`api/advice.py` 15/6，其餘全部在 `tests/`。
- 目前範圍都在 0-1 名單內；`scripts/` 沒有動。

## 下一步

1. **請你裁定腳本怎麼處理（擋住全部進度）**。建議選 A：
   - **A（建議）**：允許 `scripts/drawdown_rule_diff.py` 的兩個呼叫補 `held=False`，加上一段註解，並在 PR 說明把 0-1 的例外寫清楚。理由有三：
     - 腳本的 context 是候選（`PortfolioContext(symbol, close)`，檔頭也寫明 not-held），所以 `False` 是事實；
     - 腳本只讀 `action`，依 D-2 這是不受 `held` 影響的機器值；
     - 先例：`aa4e4194`（E2 `budget_from_default`）也改過同一支腳本。
     - 這需要 tech-architect 或 CEO 書面同意 0-1 的這個例外，也需要使用者放行這次寫入，因為系統的權限判斷擋過一次。
   - B：給 `held` 預設值。違反 G-1，不建議。
   - C：讓腳本不再呼叫 `build_advice`。改動更大，同樣超出 0-1。
2. 裁定之後，我接著做：
   - ruff format 新測試檔；
   - 寫 G-3 掃描測試和 helper 自測，自測要證明真的違規會被抓到；
   - 第 2 個 commit（接線加測試）、第 3 個 commit（G-3）；腳本的修改如果核准，獨立一個 commit；
   - 全部驗證跑完後，附上 SHA、numstat 和 PR 說明草稿，草稿涵蓋 G-1～G-5、0-1、0-2，以及 RC-1204 第 1 點：`=== null`／`!== null` 和長度判斷不算字串比對，只禁止對內容做比對。
3. 目前 worktree 的狀態：HEAD 是 `33ca32b5`，其餘修改都沒有 staged，等裁定後再接著做，你這邊不需要先處理。

相關檔案：
- /home/user/AICompany/.claude/worktrees/pr0-held-wiring/apps/stock-desk/backend/app/advice/engine.py
- /home/user/AICompany/.claude/worktrees/pr0-held-wiring/apps/stock-desk/backend/app/api/advice.py
- /home/user/AICompany/.claude/worktrees/pr0-held-wiring/apps/stock-desk/backend/tests/advice_held_cases.py
- /home/user/AICompany/.claude/worktrees/pr0-held-wiring/apps/stock-desk/backend/tests/golden/advice_held/pre_pr0_cards.json
- /home/user/AICompany/.claude/worktrees/pr0-held-wiring/apps/stock-desk/backend/tests/test_advice_held_wiring.py
- /home/user/AICompany/.claude/worktrees/pr0-held-wiring/apps/stock-desk/backend/scripts/drawdown_rule_diff.py（沒有改，是卡住的地方）
