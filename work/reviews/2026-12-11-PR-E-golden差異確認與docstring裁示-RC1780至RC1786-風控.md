# PR-E golden 差異確認與 docstring 裁示（RC-1780～RC-1786）

- 審查者：risk-compliance-officer
- 日期：2026-12-11
- 轉存：coordinator，逐字轉存 subagent 最終回報

---

# PR-E golden 差異確認與 docstring 裁示（RC-1780～RC-1786）

## 本次結論

**APPROVE，沒有 VETO。** 這次沒有新增或修改任何面向使用者的字面。

- **第 1 題，golden 差異：確認。** 範圍是 `after_exit`／`today_next_day`／`["settlement","warnings",0]` 這一處 replace。
  - after 逐字等於 RC-1730-A 代入 executed=3、missed=0、pending=0 的結果（RC-1781）。
  - 這處揭露的改變在核可範圍內（RC-1782）。
  - 和 `N168-D5` 並列沒有矛盾（RC-1783）。
  - 附一個條件給 tech-architect：不管用什麼登記機制，最後這個 list 必須恰好是「(A) 渲染句 → N168-D5」兩個元素，順序固定。
- **第 2 題，docstring：不違反 RC-1723 a，准在 PR-E 的同一個 commit 修。**
  - 我書面澄清：RC-1723 a 說的「diff 為 0」，指的是常數的值，也就是賦值右邊的字串。`#:` 英文註解不在這個範圍內（RC-1784）。
  - `SETTLEMENT_NOTHING_PENDING` 那段列為 required，`SETTLEMENT_UNAUTHORED_NOTE` 那段列為 suggested。
  - `SETTLEMENT_UNAUTHORED_NOTE` 和 (B) 在同一個回應裡不可能同時出現（RC-1785）。
- **第 3 題：RC-1668 的各條觸發條件、RC-1753 (4)、RC-1763-T，都沒有觸發**（RC-1786）。

## 各部門回報

### risk-compliance-officer

## 審查結論
APPROVE（附條件）

## 逐條意見

**[RC-1780] golden 差異書面確認（記錄，比照 2026-11-04 的格式）**

我確認以下這一處既有揭露的改變：
- scenario `after_exit`，body `today_next_day`，path `["settlement","warnings",0]`，op `replace`。
- before：「T+1 結算：依 2026-08-12 開盤價判定，成交 3 筆、未成交（MISSED）0 筆、未結算 0 筆；實際成交結果以你的券商回報為準。」
- after：「T+1 結算：各筆指令依其預定執行日的開盤價判定，成交 3 筆、未成交（MISSED）0 筆；本次結算範圍內另有未結算 0 筆，預定執行日在範圍之外的指令不計入；實際成交結果以你的券商回報為準。」

**[RC-1781] after 逐字等於 RC-1730-A 的渲染結果（核對結果）**

- RC-1730-A 定稿代入 executed=3、missed=0、pending=0 後，和上面的 after 逐字相同。我對照了三份：定稿檔第 31 行、dev-lead 交件第 113 行、worktree `wording.py:975-979` 三行串接後的值。
- 代入值的根據：golden `pre_seam_responses.json:286-363` 裡 `executed: 3`、`missed: 0`、`settled` 有 3 列、`unsettled: []`。所以會走 `if settled:` 的 (A) 分支（`service.py:1688-1691`），pending 是 `len(unsettled)` = 0。不變式 3 + 0 == 3 成立。
- 用 Read 看到的是渲染後的文字，我沒辦法比對到 byte 層級，例如全形標點。**條件（required）**：登記的 commit 裡 SEAM-T2 和 I1 的測試都要綠燈，而且要點名回報。
  - I1 是 `test_both_are_the_ruling_verbatim`，加上 `RULED[SETTLEMENT_SUMMARY]`。
  - 兩者都綠，就等於遞移證明了 after 逐 byte 等於從裁定檔重讀出來的定稿。
  - 登記檔的 after 不得手抄後就不再驗證。
- before 也核對過：它等於現行 `SETTLEMENT_SUMMARY`（主 checkout `wording.py:967-971`）代入 2026-08-12、3、0、0 的結果，在 golden 裡只出現一次（`pre_seam_responses.json:365`）。

**[RC-1782] 這處揭露的改變在核可範圍內（裁定）**

- 字面依據是 RC-1730-A 逐字核可。登記程序依 RC-1723 g 預先列出的「golden 裡的那一處」，以及 2026-11-04 第 3 點 (b)：「golden 依 E-6、E-7 另外登記」。這次正是那一處，沒有超出範圍。
- 拿掉了什麼：拿掉的只有句中的單一日期，這是 RC-1721 (ii) 和 RC-1733 裁定的方向。時間戳仍在：同一個回應裡，已判定的 3 列，每一列的 `line` 都帶「預定執行日 2026-08-12」（`pre_seam_responses.json:309`、`:333`、`:357`），有發生的並列都看得到。
- 加了什麼：「本次結算範圍內」和「預定執行日在範圍之外的指令不計入」，這就是 N-185 要的範圍限定。
- 保留了什麼：券商句、成交、未成交（MISSED）、未結算三個計數，以及「判定」這個帳冊用語。
- 結論：沒有拿掉任何保護性內容，揭露只是變得更精確。這個情境是當天就結算，舊句本身也是真的；新句不論當天或延後結算都為真。
- PR-E 合併後，2026-11-04 第 3 點的書面殘留（N-185）就解除。

**[RC-1783] 和 `N168-D5`（`[1]` 的 insert）並列：沒有矛盾（核對結果，附 1 個條件）**

- D5 的內容（`n168.json:92`）是「本次結算中，有 1 筆……R 系列買進指令，帳冊已依預定執行日開盤價判定成交……」，和 (A) 逐點相容：
  - 判定依據相同：兩句都是「依預定執行日開盤價判定」。比起舊句的「依 2026-08-12」，新句和 D5 的說法更一致。
  - 計數相容：D5 的 1 筆 R1 買進，是 (A)「成交 3 筆」裡的一筆（`pre_seam_responses.json:291-305`）。
  - 範圍相容：D5 說「本次結算中」，(A) 說「本次結算範圍內」，兩者沒有衝突。D5 末句「可再次提交全部出清」不受「不計入」影響。
- 順序錨點仍然成立：(A) 沿用 `SETTLEMENT_SUMMARY` 這個名稱（RC-1723 b），D5 的 source 寫的「緊接 SETTLEMENT_SUMMARY」仍指向同一個常數。
- 我核對了程式：只有 claim 成功的列才會進 `labeled_fills`，而且它進 `labeled_fills` 之後一定會 append 到 `settled`（`service.py:1666-1674`）。所以 W-B3 出現時一定走 (A)，W-B3 不會和 (B) 並列；N2 也一樣。
- `approved/` 底下 `today_next_day` 只有 D5 一筆登記，`n171a.json` 沒有。
- **條件（required，交 tech-architect）**：登記機制由 TA 決定。不論 replace 和 insert 用什麼順序或語意套用，`after_exit.today_next_day.settlement.warnings` 最後都必須恰好是 `[RC-1730-A 渲染句, N168-D5 after]` 兩個元素，順序固定，而且 D5 的值不變。TA 的機制如果會讓 D5 的 after、source 或 approval 有任何改動，要送我。

**[RC-1784] docstring 處置：RC-1723 a 的範圍澄清與裁示**

- **澄清（書面紀錄）**：RC-1723 a 管的是三個常數的**值**，也就是 `= (...)` 右邊的字串。目的是不讓已定稿、面向使用者的字面在沒送審的情況下被改掉。英文 `#:` docstring 不是面向使用者的文案，所以只改 docstring、不動值，**不違反 RC-1723 a**。dev-lead 之前從嚴解讀、沒有動，是正確的保守處置。
- **准在 PR-E 的同一個 commit 修，不必另開案。** 理由是這兩段的不精確是 PR-E 新增 (B) 造成的，在造成它的地方修最乾淨。
- **`SETTLEMENT_NOTHING_PENDING`（required）**：「The only warning of a settlement that judged nothing」可以讀成「凡是判定 0 筆就用這句」，這正好是 RC-1734 I6 要防止的混淆。修改方向：
  - 改寫成：只在 `pending_directives(on_or_before=as_of)` 為空、也就是範圍內沒有任何列時才渲染；
  - 範圍內有列但一筆都沒判定時，用的是 `SETTLEMENT_SUMMARY_NONE_JUDGED`；
  - 兩者要用全等比較區分，不得用前綴。
  - 「是 warnings 的唯一元素」這個事實可以保留。
- **`SETTLEMENT_UNAUTHORED_NOTE`（suggested）**：原句的「alone」在語意上已經涵蓋 (B)，所以這段沒有錯，只是不完整。可以把 (B) 加進 never-with 清單，或改成泛稱 `_settle_pending` 的任何摘要句。
- **條件（required）**：
  1. 兩個常數的值逐 byte 不變。在 `git diff` 裡，這兩個常數的 hunk 只能包含 `#:` 行。既有的全等測試要保持綠燈，包括 `test_playbook_wording.py:960` 一帶。
  2. 不得刪除或改寫既有 docstring 裡的三樣東西：定稿出處路徑、golden D1～D3 的出處、`SETTLEMENT_UNAUTHORED_NOTE` 的回審觸發句（N-175 在 unauthored 下結算、authorship 出現 true→false 路徑）。
  3. `SETTLEMENT_NO_OPEN_PRICE` 的 docstring 和值都不動。
  4. 只要符合 1～3，我就預先核可，不必送我，由 qa-reviewer 核對即可。超出 1～3 的部分要送審。
  5. PR 描述要寫明：「兩段 docstring 只是更正敘述，常數值 diff 為 0（RC-1784）」。

**[RC-1785] `SETTLEMENT_UNAUTHORED_NOTE` 和 (B)：同一個回應裡不可能同時出現（核對結果）**

- `settle_on_request`（`service.py:1553-1560`）讀到 unauthored 時，直接回傳 `warnings=[SETTLEMENT_UNAUTHORED_NOTE]`，在 `settle_pending`／`_settle_pending` 之前就 return 了。(B) 只會在 `_settle_pending:1693` 產生，所以這條路徑到不了 (B)。
- `/today` 在 unauthored 時走 `_unauthored_evaluation`（`:2161-2162`），不呼叫 `_settle_pending`（`:2047-2091` 內沒有呼叫）。
- 在 `service.py` 裡，`SETTLEMENT_UNAUTHORED_NOTE` 只在 `:1559` 被引用。authored 路徑永遠不會帶這句。
- authorship 在每個請求開頭只讀一次，所以單一回應只會走其中一條分支。
- 兩句如果同時出現，會有實質矛盾：一句是「本次未執行結算」，另一句是「本次結算沒有判定任何指令」。因此這個互斥是必要的。回審觸發維持 2026-11-04 第 2 點的兩條，另外補一條：**任何路徑讓這兩句出現在同一個 `settlement.warnings` 裡**。
- 沒有核對的部分：`_unauthored_evaluation` 回傳的 `settlement` 是不是 null（我沒讀到 return 那段），以及前端會不會把前後兩次回應疊在一起顯示（前端這輪沒讀）。這兩點沿用 2026-11-04 C17 的認定。

**[RC-1786] RC-1668、RC-1763-T 等觸發條件：都沒有觸發（記錄）**

- **RC-1668 原第 1、4 條和 2′、3′**：沒有觸發。PR-E 沒碰資料層，沒碰 `Directive.data_status` 和 `source`，也沒中文化來源代號。前端 diff 為 0，這點採信 dev-lead，I6 的前端全範圍確認仍交 qa-reviewer。
- **第 5 條**：沒有觸發。T1～T3、T7～T9 的渲染點不在 diff 裡。
- **第 6 條**：沒有觸發。S1 的值和呼叫點沒有變：`settlement_no_open_price(` 在 `:1157`、`:1633`，`claim_directive` 和 `batch_blocking_claim` 在 `:1642`、`:1645`。這些行號和主 checkout 完全一致，RC-1774 第 3 點的 PR-C 鎖定位置也沒動。
- **第 7 條**：沒有觸發。RC-1710-B 在 `plan_emergency_exit` 裡，沒有改動。
- **RC-1753 (4)**：沒有觸發。probe 的 T5、T6 不在 staged 清單（dev-lead 列出的 8 個測試檔）裡。PR-E 也沒改任何會寫進 `rule_summary` 的模板。
- **RC-1763-T**：沒有觸發。worktree 的 `plan_emergency_exit` 逐批迴圈（`service.py:399-456`），包括 `if snapshot is None:` 分支和 `Directive(...)` 的建構，和主 checkout 的同一段逐行相同。
- 限制：我比對的對象是主 checkout 的工作樹，不是 worktree 的 git base，staged diff 也沒有自己跑。**條件（required，交 qa-reviewer）**：用 `git diff --cached` 確認 `service.py` 的 hunk 只在 `_settle_pending` 的摘要分支（約 `:1686-1694`），而且 `plan_emergency_exit` 的 hunk 是 0。只要有出入，就送我重判本條。

## 否決理由
無。

## 驗證

全程唯讀，只用 Read、Glob、Grep。沒有修改任何檔案，沒有跑測試或 git，沒有遞迴搜尋 `apps/`（只對指定的單一檔案做 Grep，對單一目錄做 Glob），沒有讀 `.env*`。

讀過的檔案：
- `/home/user/AICompany/work/reviews/2026-12-11-PR-E結算摘要句交件-停在golden-dev-lead.md`：全文
- `/home/user/AICompany/work/reviews/2026-12-11-PR-E結算摘要句與PR-F出清版HOLDING_NOTE逐字審-RC1730至RC1746-風控.md`：全文
- `/home/user/AICompany/work/reviews/2026-12-11-RC1716-1712另案裁示-RC1720至RC1728-風控.md`：全文
- `/home/user/AICompany/work/reviews/2026-11-04-結算句golden差異確認-風控.md`：全文
- `/home/user/AICompany/work/reviews/2026-12-11-RC1653-1654逐字審與前案裁示-RC1660至RC1672-風控.md`：:150-194（RC-1668）
- `/home/user/AICompany/work/reviews/2026-12-11-PR-C與RC1703風控審查-RC1770至RC1779-風控.md`：:60-99
- `/home/user/AICompany/work/reviews/2026-12-11-PR-A實作差異審查-RC1750至RC1755-風控.md`：用 Grep 查 RC-1753
- worktree 的 `wording.py`：:955-1034
- worktree 的 `service.py`：:368-477、:1520-1719、:2047-2091、:2140-2174
- worktree 的 golden：`pre_seam_responses.json:284-366`，加上 Grep；`approved/n168.json`（N168-D5）；`approved/` 用 Glob 列出
- 主 checkout `/home/user/AICompany/apps/stock-desk/backend/app/playbook/wording.py` 和 `service.py`：用 Grep 對照舊 `SETTLEMENT_SUMMARY`、三個鎖定常數的值、`plan_emergency_exit` 迴圈、`_settle_pending` 的關鍵行
- 在 `work/` 用 Grep 查 `RC-178\d`：沒有命中，RC-1780～RC-1786 沒有撞號

沒有驗證的事項：
- byte 層級的逐字相等，改由 RC-1781 的測試條件把關；
- staged diff 的實際範圍，由 RC-1786 交 qa-reviewer 確認；
- 前端；
- `_unauthored_evaluation` 回傳的 `settlement` 值。

## 下一步

1. **coordinator**：逐字轉存本回報，登記 RC-1780～RC-1786。轉存後的路徑要提供給 TA 和 dev-lead，作為登記檔 `source` 欄位的引用。
2. **tech-architect**：決定擁有者檔名、id、approval，以及和 D5 同一個 list 的處置方式，但必須滿足 RC-1783 的最終 list 條件。source 欄位要指向 RC-1730 的裁定檔和本確認檔。
3. **dev-lead**：拿到 TA 的書面之後，依 RC-1784 修正兩段 docstring，然後建登記檔。常數、呼叫點、測試、登記、docstring 放在同一個 commit，全套測試綠燈，並點名回報 SEAM-T2 和 I1 都是綠燈。
4. **qa-reviewer（含 Codex）**：除了原本 RC-1723 h 的範圍，再加查三件事：
   - RC-1784 第 1～3 點（docstring 的 hunk 只有 `#:` 行）；
   - RC-1786 的 `git diff --cached` 範圍；
   - I6 的前端全範圍確認。
5. **qa-e2e**：依 I8 擷取兩張畫面，交我書面複核。
6. **product-manager**：PR-E 合併後，在 N-171 PRD 把 N-185 標為解除，依據 RC-1782。
