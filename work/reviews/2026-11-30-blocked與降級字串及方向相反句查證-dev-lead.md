# blocked／降級字串數字與方向相反句查證（RC-981、RC-987）

- 審查者：dev-lead
- 日期：2026-11-30
- 轉存：coordinator，逐字轉存 subagent 最終回報

---

## 本次結論

1. **RC-981 / E-2 的前提成立，但只就「數字」而言。** `blocked_notices`、`downgrade_notices` 的三種字串都不含 ATR、觀察值或百分比。`per_trade_loss` 被違反時，blocked 那一句只會帶固定的序號 4 和固定名稱「單筆最大可承受虧損」。還有一點要說：這句話是否出現，本身取決於用 ATR 算出的 `violated` 判定。不過同一張卡的清單在 `unusable` 下，cap 4 原本是違反時照樣顯示「已違反」（RC-949），所以兩邊說法一致，不會出現 RC-981 擔心的「清單寫無法評估、blocked 區塊卻寫擋下」。
2. **RC-987 第三點有反例。** `hasOpposingDirections` 為真時，`action` **不一定**來自權重較高的一方，共有三種情況：(a) 建設方向較重時，`action` 一律被改成 `hold`，資料完整度不足時改成 `insufficient_data`；(b) 中性方向（`hold` 規則）比兩邊都重時，結論是 `hold`，兩邊都不代表；(c) 防禦和建設權重相同時，依偏防禦的規則判給防禦方，談不上「較高」。只有防禦方向嚴格最重時，原句才成立。另外，引擎裡**沒有** `stop_loss` 優先覆蓋。上限阻擋和預算預設在方向相反的情況下**永遠不會觸發**，不構成例外。
3. 以上全部是讀程式碼推得，沒有跑測試，也沒有用實際資料驗證過。

## 各部門回報

### dev-lead

**版本確認**（git 指令輸出）：主工作樹在 `product/stock-desk`，HEAD 是 `9ef23fca`。`195a6b28` 是它的祖先，`git diff --stat 195a6b28 HEAD -- apps/` 沒有輸出，所以程式碼和 `195a6b28` 完全相同。

---

#### 問題 1：兩組 notice 的字串模板與變數來源（讀程式碼推得）

組字串的地方只有 `engine.py`。`app/api/advice.py` 沒有出現 `blocked_notices`／`downgrade_notices` 字樣（單檔 Grep），卡片原樣放進回應（`app/api/advice.py:284`），中間沒有後處理。

| # | 寫入哪組 | 模板原文 | 位置 | 變數與來源 |
|---|---|---|---|---|
| D-1 | `downgrade_notices` | `f"另有 {len(defensive)} 條防禦型規則同時命中（{names}），加碼建議改為觀望。"` | `engine.py:385-387` | `len(defensive)`：命中的防禦型規則條數（`engine.py:379-381`），是條數，不是指標值。`names`：用「、」串起的 `rule.name`（`engine.py:383`），來自 `rules/default.yaml` 的固定名稱，例如「均線空頭排列」「目前回撤深於三成」（`default.yaml:38-194`）。「兩成」「三成」是規則檔寫死的門檻，不是算出來的值 |
| D-2 | `downgrade_notices` | `BUDGET_FROM_DEFAULT_NOTICE`，原文見下 | 定義在 `engine.py:106-109`，寫入在 `engine.py:406` | 沒有變數，是常數 |
| B-1 | `blocked_notices` | `f"加碼建議被第 {check.index} 條上限（{check.name}）擋下。"`，每一條 `violated` 的上限一句 | `engine.py:396-398` | `check.index`：`enumerate(LIMIT_IDS, start=1)` 的序號（`limits.py:1565, 1569`），順序寫死在 `limits.py:75-81`，`per_trade_loss` 固定是 4。`check.name`：`LIMIT_NAMES[limit_id]`（`limits.py:1571`），`per_trade_loss` 固定是「單筆最大可承受虧損」（`limits.py:96`） |

`BUDGET_FROM_DEFAULT_NOTICE` 字面（`engine.py:106-109`，兩段相接）：
> 風險預算目前使用預設值（原本存的內容沒有通過驗證），加碼建議改為觀望，不提供買進股數；在設定頁確認覆寫風險預算後，恢復依規則判定。

**ATR 算出的數字在哪裡**：只在 `LimitCheck.detail`／`observed`。`_check_per_trade_loss` 被違反時，detail 是 `f"{basis}，觸及停損時的損失約佔總資產 {format_percent(loss_ratio)}，已達或超過上限 {format_percent(threshold)}。"`（`limits.py:1370-1373`），`observed=loss_ratio`（`limits.py:1376`）。這些只進 `limits_check`（`engine.py:433`），B-1 不讀 `check.detail`／`check.observed`，所以兩組 notice 都不帶這些數字。

**和日線有關、但不是數字的部分，提供風控參考**：
- B-1 第 4 條那一句會不會出現，取決於 `per_trade_loss` 判定為 `violated`，而這個判定用到 ATR（`limits.py:1361-1369`）。也就是說，這句話傳達的是「依 ATR 算出的結論」，只是沒有數字。
- 一致性方面：`LimitsCheckList.tsx:56-58` 在 `barsUnusable` 下，後端的 `violated` 不會被改寫，照樣顯示「已違反」狀態（註解標 RC-949）。只有不是 `violated` 時才改成「無法評估」。由於 B-1 只在 `violated` 時產生，同一張卡上的清單和 blocked 區塊說法一致：都說違反，都不帶數字（清單的觀察值那一行在 `:89-93` 隱藏）。
- D-1 的條數和規則名稱反映「哪些規則依日線命中」。這和同一張卡「命中規則」清單揭露的內容相同：`unusable` 下只換標題，清單照列（`AdviceCardView.tsx:183-211`）。

---

#### 問題 2：方向相反時，`action` 是否一定來自權重較高的一方（讀程式碼推得）

**前端顯示條件**：`AdviceCardView.tsx:253-257` 只看 `hasOpposingDirections(advice)`。它的定義在 `AdviceCardView.tsx:112-115`：`direction_weights` 同時有 `defensive` 和 `constructive` 就為真，有沒有 `neutral` 都不影響。它不讀 `action`、`aggregated_action`，也不讀 `barsUnusable`。此外，操作摘要的 headline 來自 `card.action`（`lib/operationSummary.ts:452-453`）。

**引擎怎麼選 action**：
- `direction_weights` 和 `matched` 都只算真正命中的規則（`engine.py:216-218, 362`）。所以 `hasOpposingDirections` 為真，就代表 `matched` 裡至少有一條防禦型規則。
- 先比方向：權重總和大的方向勝出，同分時依 `DIRECTION_PRECEDENCE = (defensive, neutral, constructive)`（`engine.py:99, 242-244`）。
- 再在勝出方向內挑權重最重的 action，同分時依 `ACTION_PRECEDENCE`（`engine.py:85, 222, 251-259`）。
- 選出來的是 `aggregated`（`engine.py:366`），接著依序過閘門：資料過少（`:372-375`）、防禦閘（`:376-387`）、上限（`:393-398`）、預算預設（`:404-406`）。

**反例（原句不成立）**：

- **反例 A：建設方向較重。** 條件是 constructive 總和大於 defensive 和 neutral。這時 `aggregated="add"`，然後：
  - 完整度 ≥ 0.5：一定進 `engine.py:376-387`。因為方向相反就代表有防禦規則命中，`action` 變成 `"hold"`，並加上 D-1 那句降級提示。
  - 完整度 < 0.5：在 `engine.py:372-375` 先變成 `"insufficient_data"`。
  
  兩種結果都不是權重較高的建設方。這是**必然**結果，不是少數邊角情況。同一張卡上的琥珀色降級區塊（D-1）會寫「加碼建議改為觀望」，正好和原句矛盾。順帶一提，`operationSummary.ts:235, 258-267` 在 `action !== aggregated_action` 時不引用任何規則當依據，前端其他地方已經意識到這種改寫。
  - 以 `default.yaml` 的權重舉例：`uptrend_ma_stack` 0.5 加 `macd_histogram_positive` 0.35，共 0.85，大於 `kd_high_level_weakening` 0.35，結果是 hold。我只讀了名稱和權重（`default.yaml:37-131`），沒有核對這些條件實際上能不能同時成立。

- **反例 B：中性方向最重。** 條件是 neutral 總和嚴格大於 defensive 和 constructive。這時 `aggregated="hold"`（`engine.py:243, 256-259`），`hold` 不屬於相反的任何一方。
  - 權重舉例：`volume_spike_watch` 0.3 加 `concentration_watch` 0.3，共 0.6，大於 `kd_high_level_weakening` 0.35，也大於 `macd_histogram_positive` 0.35（`default.yaml:128-131, 56-59, 180-195`）。能不能同時命中同樣沒有核對。

- **反例 C：防禦和建設同分，且是最重的方向。** 依 `DIRECTION_PRECEDENCE` 判給防禦方（`engine.py:99, 243`）。結論確實來自防禦方，但「權重較高」字面上不成立，因為兩邊一樣重。
  - 權重舉例：`kd_high_level_weakening` 0.35 對 `macd_histogram_positive` 0.35。

**不構成例外的機制**：
- **`stop_loss` 優先覆蓋：不存在。** `stop_loss` 只在同方向、同權重時優先（`engine.py:85, 222`）。防禦方向勝出時，可能出現 `reduce` 較重、所以 action 是 `reduce` 的情況，但仍屬防禦方，原句成立。
- **防禦方向嚴格最重**：`aggregated` 是防禦型 action，後面所有閘門都只作用在 `add` 或「沒有任何命中」（`engine.py:373, 376, 393, 404`），所以 action 保持不變，原句成立。
- **上限阻擋、預算預設**：方向相反時，走到 `engine.py:393` 和 `:404` 的 action 不可能是 `add`，因為已經被 `:372-387` 改掉了。所以這時 `blocked_notices` 一定是空的，`BUDGET_FROM_DEFAULT_NOTICE` 也一定不會出現。

**技術觀察（給風控，不是定案）**：原句要嚴格成立，條件大約是「`action === aggregated_action`，且 `ACTION_DIRECTION[action] === "defensive"`，且 defensive 權重嚴格大於 constructive」。實際要改字面還是改顯示條件，由風控裁示、creative-lead 起草，我不自行決定。

## 驗證

讀過的檔案，全部唯讀：
- `/home/user/AICompany/apps/stock-desk/backend/app/advice/engine.py`：全文（1-507）
- `/home/user/AICompany/apps/stock-desk/backend/app/advice/limits.py`：70-109、900-939、1352-1401、1540-1584，以及單檔 Grep
- `/home/user/AICompany/apps/stock-desk/backend/app/advice/rules/default.yaml`：單檔 Grep（id/name/action/weight 四個欄位）
- `/home/user/AICompany/apps/stock-desk/backend/app/api/advice.py`：150-296，以及 `app/api` 目錄 Grep
- `/home/user/AICompany/apps/stock-desk/frontend/app/position/[symbol]/AdviceCardView.tsx`：95-274
- `/home/user/AICompany/apps/stock-desk/frontend/app/position/[symbol]/LimitsCheckList.tsx`：25-116
- `/home/user/AICompany/apps/stock-desk/frontend/app/position/[symbol]/OperationSummaryPanel.tsx`、`/home/user/AICompany/apps/stock-desk/frontend/app/lib/operationSummary.ts`：只做單檔或單目錄 Grep
- `/home/user/AICompany/work/reviews/2026-11-30-ADR-0045補充一審查-RC980至RC987-風控.md`：RC-981、RC-987 段落

沒有做的事：沒有跑 pytest／vitest，沒有用實際資料重現反例，沒有核對反例 A／B／C 的規則條件在真實行情下能否同時成立，也沒有追 candidate 分支（未持有標的，`operationSummary.ts:422` 起）的 headline 字面。沒有讀 `.env*`，沒有碰 `backend/data/`，沒有對 `apps/` 做遞迴搜尋，沒有改任何檔案。

## 下一步

1. **coordinator**：把問題 1 的結論轉給 tech-writer／F-2 任務單：E-2「第二列不變」的前提成立，兩組 notice 不含數字；附 B-1 的「判定依賴 ATR，但和清單的『已違反』一致」這一點。
2. **coordinator → risk-compliance-officer**：依 RC-987 的要求，把問題 2 的反例 A、B、C 送風控。反例 A 是必然發生的，建議和 W-20 一起裁示：這句在 `usable` 下的字面或顯示條件也要處理。
3. **frontend-engineer**：等風控裁示後才動 `AdviceCardView.tsx:253-257`，不得自行調整。
4. **CEO**：目前沒有需要你決定的事。
