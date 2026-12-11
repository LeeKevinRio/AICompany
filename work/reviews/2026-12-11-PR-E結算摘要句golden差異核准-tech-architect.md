# PR-E 結算摘要句 golden 差異核准（RC1716-D1）

- 審查者：tech-architect
- 日期：2026-12-11
- 轉存：coordinator，逐字轉存 subagent 最終回報

---

# PR-E（RC-1716）golden 差異登記裁定：RC1716-D1 與 N168-D5 同 list

## 一、本次結論

四點都裁好了，不需要 CEO 裁示。

1. **登記方式：不另立 `rc1716.json`，改在 `approved/n168.json` 的 `deltas` 末尾追加一筆，`id` 為 `RC1716-D1`。**
   - 原因：我讀了 `seam_helpers.py:291-300`。不同擁有者的差異只要落在同一個 list，`expected_bodies` 一律拋 `RegistryError("... shares ... with n168")`。開新檔一定會讓 T2 轉紅，要綠就得改守門機制。
   - 本報告「B. 書面核准」一節就是 E-7 第 3 點要求的逐 id 書面核准。JSON 片段已寫成可逐字落檔的版本。
   - **需要風控另外書面確認。** 這筆改變了面向使用者的既有揭露：句中拿掉「依 2026-08-12」，「未結算」改成以範圍限定的說法。RC-1730 只核可字面，沒有提到 golden（我 grep 過，該檔沒有任何 golden 確認）。請比照 `2026-11-04-結算句golden差異確認-風控.md` 另出一份確認。
2. **和 N168-D5 可以並存，套用順序不影響結果。** 這是讀 `expected_bodies` 確認的，不是推定。golden 的這個 list 原本只有 1 個元素（`pre_seam_responses.json:364-366`）：
   - 先 D5 再 RC1716-D1：`[S]` → `[S, W-B3]` → `[A, W-B3]`。
   - 反過來：`[S]` → `[A]` → `[A, W-B3]`。

   兩種順序結果相同。D5 插在 `[1]`，不會移動 `[0]`，所以 replace 的 `before` 檢查兩種順序都通過。真正擋路的只有跨擁有者的 list 檢查；放在同一個檔裡，`other == registration.owner`，就不會觸發。
3. **給 dev-lead 的實作條件：** 共 C-1～C-11，見「D. 對實作的約束」。重點是登記檔和現有的 11 個 staged 檔放進同一個 commit，共 12 個檔，而且這個 commit 要全綠。
4. **需要 ADR 補記：釐清八（E-34～E-36）。** 這次裁定在 E-6 第 1 點和 QB-12 的「PR 只改自己的登記檔」上開了一個例外，也重新界定了補充五 X-13 第 2 點 (a)「恰好 D1～D5」的適用期間。不寫下來的話，qa-reviewer 照字面會判 BLOCKING。草案見「C. 釐清八全文」。

## 二、各部門回報

### tech-architect（本人，唯讀）

#### 評估摘要

採用「保管者檔追加」：差異登記在這個 list 已經有差異的擁有者檔（`n168.json`）末尾，`id` 用發起案的前綴。以下方案都否決：

- 另立 `rc1716.json`（機制會拒絕）；
- 修改 `seam_helpers` 的共用檢查（會弱化守門）；
- `id` 改叫 `N168-D6`（來源會被誤認）；
- 把 D5 搬出 `n168.json`（會動到已經合併的核准鏈）；
- 重錄或遮蔽 golden（VETO）。

#### A. 方案比較

| 方案 | 優點 | 缺點 | 風險 | 結論 |
|---|---|---|---|---|
| (a) 新檔 `approved/rc1716.json` | 檔名等於發起案，名實相符 | `expected_bodies` 檔案依序為 n168 → n171a → rc1716。處理到 rc1716 時，key `(after_exit,today_next_day,settlement,warnings)` 已經被 n168 佔用，必拋 `shares`，T2 必紅。要綠只能改機制 | 為了一筆差異改守門 | 否決 |
| (b) 在 `n168.json` 末尾追加，`id` 為 `RC1716-D1` | 機制零改動，T2 原生支援；同檔內套用順序寫在檔案裡，看得見；`id`、`source`、`approval` 保留真正的來源 | 檔名和 `owner` 不再代表每筆差異的發起者；字面上破了 E-6 第 1 點、QB-12、X-13 (a) | 被當成隨意改別人檔的先例。對策：E-34 規定逐案停住、只准追加、設上限 | **採用** |
| (c) 同 (b)，但 `id` 為 `N168-D6` | 同 (b) | 來源錯置，日後會以為是 N-168 定的 | 追溯錯誤 | 否決 |
| (d) 改 `seam_helpers`，允許不同擁有者在同一個 list 的不同 index | 檔名名實相符 | 要另走 test-only 機制 PR（E-10）；跨檔順序取決於檔名排序，insert／remove 造成的位移無法在單一檔裡判斷 | 守門變弱 | 否決（E-34 第 6 點保留為日後的升級路徑） |
| (e) 把 D5 搬出 `n168.json`，和 RC1716-D1 一起放進新檔 | 單一保管者 | 改動已合併的 N-168 登記與 X-13 核准鏈 | 已合併的審查紀錄失效 | 否決 |
| (f) 重錄或手改 golden，或遮蔽 `warnings` | — | 違反 E-5，也違反 E-6 第 4 點的禁止事項 | T2 變成自己比自己 | **VETO** |

#### B. 書面核准（E-7 第 3 點；`approval` 指向的就是本段）

tech-architect 依補充四釐清二 E-6 第 4 點、E-7 第 3 點，以及本次釐清八 E-34，核准 **RC1716-D1**，附以下條件：

1. `after` 逐字等於 RC-1730-A 定稿，以 golden 情境的值 `executed=3`、`missed=0`、`pending=0` 渲染。
   - 依據是 golden `:290-363`：settled 三列都是 executed，`unsettled` 為 `[]`。我手算的結果和 dev-lead 列的 `after` 一字不差。
2. 渲染條件：`_settle_pending` 中 `settled` 非空時輸出 (A)（RC-1723 b）。只佔 `settlement.warnings` 的 1 個元素，位置不變，仍在 `[0]`。W-B3 緊接在 SUMMARY 之後的錨點，以及補充三規定的 SUMMARY → W-B3 → N2 順序，都不受影響。
3. 要等風控書面確認這處既有揭露的改變（E-7 第 3 點後半）之後才可以 commit。
4. 依 C-1～C-11 以原子 commit 落地。

可逐字落檔的 JSON：插在 `n168.json` 中 N168-D5 物件之後。D5 結尾那一行 `  }` 改成 `  },`，再接上下面這段。縮排沿用原檔的 1 格空白階層。

```json
  {
   "id": "RC1716-D1",
   "source": "風控 RC-1730-A SETTLEMENT_SUMMARY 逐字定稿（work/reviews/2026-12-11-PR-E結算摘要句與PR-F出清版HOLDING_NOTE逐字審-RC1730至RC1746-風控.md）；方向與 golden 另行登記：work/reviews/2026-12-11-RC1716-1712另案裁示-RC1720至RC1728-風控.md RC-1723（b、g）；渲染條件：_settle_pending 中 settled 非空時輸出；既有揭露改變確認：work/reviews/2026-12-11-PR-E結算摘要句golden差異確認-風控.md；登記於保管者檔依 ADR-0035 補充四釐清八 E-34",
   "approval": "work/reviews/2026-12-11-PR-E結算摘要句golden差異核准-tech-architect.md",
   "scenario": "after_exit",
   "body": "today_next_day",
   "path": [
    "settlement",
    "warnings",
    0
   ],
   "op": "replace",
   "before": "T+1 結算：依 2026-08-12 開盤價判定，成交 3 筆、未成交（MISSED）0 筆、未結算 0 筆；實際成交結果以你的券商回報為準。",
   "after": "T+1 結算：各筆指令依其預定執行日的開盤價判定，成交 3 筆、未成交（MISSED）0 筆；本次結算範圍內另有未結算 0 筆，預定執行日在範圍之外的指令不計入；實際成交結果以你的券商回報為準。"
  }
```

- 這兩個路徑是預先指定給 coordinator 轉存用的：
  - `approval`：本報告；
  - `source` 末段：風控確認檔。

  如果實際檔名不同，只替換這兩個路徑字串，其他字元一律不動。
- `before`、`after` 裡的全形「：」「（）」「；」「，」「。」都逐字照抄。

#### C. 釐清八全文（附在 `work/reviews/2026-11-03-ADR0035補充四與N171評估-tech-architect.md` 檔末、釐清七之後）

```
## 釐清八（tech-architect 2026-12-11，已合併擁有者的 list 上出現後續差異的登記方式；RC1716-D1）

- 性質：依 E-6 第 4 點裁定；釐清 E-6 第 1 點、E-12 QB-12「PR 只改自己的登記檔」與補充五 X-13 第 2 點 (a) 在擁有者 PR 合併之後的適用。不改 golden、不改 `GOLDEN_SHA256`、不改 `tests/seam_helpers.py` 與 `tests/test_playbook_today_seam.py`，不改任何 SEAM 斷言，不授權重錄。
- 依據：釐清二 E-5～E-7、E-12；補充五 X-13；風控 `work/reviews/2026-12-11-RC1716-1712另案裁示-RC1720至RC1728-風控.md` RC-1723 g；`work/reviews/2026-12-11-PR-E結算摘要句與PR-F出清版HOLDING_NOTE逐字審-RC1730至RC1746-風控.md` RC-1730-A；dev-lead `work/reviews/2026-12-11-PR-E結算摘要句交件-停在golden-dev-lead.md`。
- 核准檔：`work/reviews/2026-12-11-PR-E結算摘要句golden差異核准-tech-architect.md`。

### E-34 保管者檔
1. 後續 PR 的差異落在某個 list（或葉節點）上，而該 list 已有其他擁有者的已登記差異時，E-6 第 4 點的「PR 停住、由 tech-architect 裁定」照舊，逐案逐 id。
2. 裁定准許時，差異登記在該 list 既有差異的擁有者檔（下稱「保管者檔」），不另立擁有者檔：
 - `owner` 欄與檔名不改；
 - `id` 用發起案的前綴（例：`RC1716-D1`），不得沿用保管者前綴；
 - `approval` 寫 tech-architect 逐 id 核准檔的路徑；`source` 另註「依釐清八 E-34」。
3. 只准在保管者檔 `deltas` 的末尾追加；既有各筆（含 `added_keys`、`filled`）零 diff；不得改既有差異的 index、op 或順序。
4. 前提：保管者的擁有者 PR 已合併進 product。並行期（保管者 PR 未合併）不適用本條，仍依 E-6 第 4 點原意，由 tech-architect 另裁。
5. 理由：
 - `seam_helpers.expected_bodies` 對不同擁有者共用 list 一律拋 RegistryError，這是 E-6 第 4 點的守門，不為單筆差異弱化；
 - 同一個 list 的套用順序寫在同一個檔內、明示可審，不依賴檔名排序。
6. 上限：同一個保管者檔依本條追加的發起案達 3 案，或新差異須在已有 insert／remove 的 index 之前做 insert／remove（順序會影響結果）時，停止使用本條，改由 tech-architect 評估以 test-only PR 修改機制（E-10 程序）。
7. 補充五 X-13 第 2 點 (a)「`deltas` 恰好是 D1～D5」是 N-168 PR 的合併條件。N-168 合併後，`n168.json` 的 `deltas` 為 D1～D5 加上依本條核准的各筆；D1～D5 仍零 diff。
8. QB-12「PR 只改自己的登記檔」的例外，只限依本條、有逐 id 核准檔明文指定的追加。

### E-35 RC1716-D1
| id | 檔 | scenario | body | path | op | 同 list 既有差異 |
|---|---|---|---|---|---|---|
| RC1716-D1 | approved/n168.json | after_exit | today_next_day | ["settlement","warnings",0] | replace | N168-D5（insert [1]） |
1. `before` 為 golden `pre_seam_responses.json:365` 原值；`after` 為 RC-1730-A 以 executed=3、missed=0、pending=0 渲染的結果。
2. 套用順序：本筆在 D5 之後。golden 該 list 長度為 1，D5 插在 [1] 不位移 [0]，所以順序不影響結果；仍以檔內順序為準。
3. 風控依 E-7 第 3 點，書面確認本處既有揭露的改變。
4. 實際 diff 若多出或少掉任何一處，PR 停住。

### E-36 S-7 增列檢查項（併入 QB-12）
- `approved/` 下沒有新檔；`n171a.json` 零 diff。
- 保管者檔的 diff 只有：最後一個既有物件的結尾 `}` 改成 `},`，以及末尾新增的物件；`git diff -U0` 中以 `-` 開頭的內容行恰好 1 行。
- 新物件的 `id` 前綴為發起案；`approval` 路徑存在；`approval` 檔中有逐 id 核准；屬於 E-7 第 3 點後半者，有風控確認檔。
- E-34 第 6 點的上限未觸發。
```

**ADR-0035 檔頭第 8 行的註記**：把「另見同檔末「釐清一」～「釐清七」」改成「～「釐清八」」，並在括號開頭加上「釐清八（2026-12-11）：已合併擁有者 list 的後續差異登記在保管者檔 E-34、RC1716-D1 E-35、QB-12 增列 E-36；」。依前例只改檔頭註記，本文不改。

**Consequences（含壞處）**
- 好處：
  - 守門機制零改動；
  - 同一個 list 的套用順序可以在單一檔內審查；
  - 每筆差異的來源仍可由 `id`、`approval` 追溯。
- 壞處：
  - `n168.json` 的檔名和 `owner` 不再等於每筆差異的發起者，看歸屬要看 `id` 前綴，不能看檔名；
  - 若有其他未合併的 PR（例如 PR-F）也在 `n168.json` 末尾追加，合併時會有文字衝突。只能保留兩筆，若落在同一個 list，要重送裁定；
  - E-34 第 6 點的上限一觸發，就要做機制 PR。

#### D. 對實作的約束（每條都可以機械核對）

- **C-1｜commit 範圍。** 一個 commit，內容是現有 11 個 staged 檔加上 `apps/stock-desk/backend/tests/golden/seam/approved/n168.json`。`git show --stat HEAD` 恰好 12 個檔。
- **C-2｜n168.json 的 diff 形狀。** `git diff -U0 HEAD~1 HEAD -- .../approved/n168.json`：
  - 以 `-` 開頭的內容行恰好 1 行，就是 D5 結尾的 `  }`；
  - 新增的內容逐字等於 B 節的 JSON 片段，加上 `  },` 那一行；
  - `owner`、`added_keys`、`filled`、N168-D1～D5 零 diff。
- **C-3｜沒有其他登記變動。** `approved/` 下只有 `.gitkeep`、`n168.json`、`n171a.json`，`n171a.json` 零 diff。
- **C-4｜守門零 diff。** 下列四個檔在這個 commit 的 diff 都是 0：`pre_seam_responses.json`、`seam_helpers.py`（含 `GOLDEN_SHA256`）、`test_playbook_today_seam.py`、`frontend/`。
- **C-5｜沒有殘留，id 唯一。** 在 `approved/` 下：
  - grep `<<`，結果 0 筆；
  - grep `RC1716-D1`，恰好 1 筆。
- **C-6｜`after` 逐字核對。** qa 用 golden `:290-363` 的值（3 列 executed、`unsettled` 為 `[]`）手算 RC-1730-A 的渲染結果，和 `after` 逐字相同；`before` 和 golden `:365` 逐字相同。
- **C-7｜變異（commit 前由 dev-lead 做，每項還原後用 `cmp` 和原檔比對，列在 PR 說明）：**
  - 拿掉 RC1716-D1 → T2 紅，差異只在 `[0]`；
  - 把 RC1716-D1 搬到新檔 `rc1716.json`（`owner` 為 rc1716）→ T2 紅，訊息含 `shares`；
  - 把 `after` 改一個字 → T2 紅。
- **C-8｜整個 commit 綠燈。** `pytest` 0 failed，coverage ≥ 90%；`ruff check`、`ruff format --check`、`mypy app tests` 全部通過。
- **C-9｜`_settle_pending` 不新增讀取。** 這個 commit 在 `service.py` 的新增行中，不含 `self._store.`，也不含 `pending_directives(`。釐清三與 QB-7 的白名單維持兩處。
- **C-10｜先有依據，再 commit。** 下面兩個檔都已經存在，才可以 commit：
  - `/home/user/AICompany/work/reviews/2026-12-11-PR-E結算摘要句golden差異核准-tech-architect.md`；
  - 風控確認檔（預定路徑 `/home/user/AICompany/work/reviews/2026-12-11-PR-E結算摘要句golden差異確認-風控.md`）。

  JSON 中的兩個路徑字串要和實際路徑相同。
- **C-11｜PR 說明與合併方式。**
  - PR 說明要列出：RC1716-D1；「T2 在登記前為紅，差異只在 RC1716-D1，登記後轉綠」；依據為釐清八 E-34。
  - 不 rebase、不 force push，以 merge commit 合併（E-14 第 2 點 (d)）。

#### 其他
- dev-lead 已知限制裡的兩段 docstring：這不是架構問題。受 RC-1723 a 的 diff 為 0 約束，不得在 PR-E 內改；要改就另開 PR，先經風控。

### 其他部門
本次沒有其他部門參與，屬純裁示。

## 三、驗證

**讀過的檔案**
- dev-lead 交件全文。
- 風控 RC-1730 檔 `:1-100`。另外對全檔 grep「golden」，確認沒有本筆的確認。
- RC-1720～1728 檔 `:120-179`，含 RC-1723。
- 釐清二全文（E-4～E-12）。
- N171A 核准檔全文（作為前例）。
- 補充五 X-13（`:287-306`）。
- ADR-0035 檔頭 `:1-20`。

**讀過的 worktree 程式**（`/home/user/AICompany/.claude/worktrees/pr-e-summary/apps/stock-desk/backend/tests/`）
- `test_playbook_today_seam.py` 全檔；
- `seam_helpers.py` 全檔，重點是 `:266-328` 的 `_parent`、`expected_bodies`，以及 `:228-237` 的檔名排序與 `id` 唯一性檢查；
- `approved/n168.json`、`approved/n171a.json` 全檔；
- golden `pre_seam_responses.json:290-366`。

**編號查重**
- grep 確認 `RC1716-D` 在 `work/reviews/` 沒有出現過。
- E 編號既有的最大值是 E-33，所以新條文從 E-34 起編。
- QB-19～21 已經被其他案子用掉，所以這次不開新的 QB 編號，改成併入 QB-12。

**沒驗證到的事**
- 我沒有執行任何測試。「golden 套上既有登記之後，差異恰好 1 個葉節點」引用的是 dev-lead 的 scratch probe，由 C-7、C-8 在實際 commit 上證明。
- 我沒有讀 staged 的 `service.py` diff。C-9 交給 qa 核對。
- 我沒有查 PR-D、PR-F 等其他未合併 PR 是否也改了 `approved/n168.json`，或碰到 golden 的同一個 list。如果有，依 E-34 第 1 點停住送我。

**本次限制**
- 只用 Read、Glob、Grep，沒有修改任何檔案；
- 沒有遞迴搜尋 `apps/`；
- 沒有讀 `.env*`；
- 沒有使用 git。

## 四、下一步

1. **coordinator：**
   - 把本報告逐字轉存到 `/home/user/AICompany/work/reviews/2026-12-11-PR-E結算摘要句golden差異核准-tech-architect.md`。檔名若不同，通知 dev-lead 依 C-10 同步改 JSON。
   - 把 C 節的釐清八交給 tech-writer，附到 `/home/user/AICompany/work/reviews/2026-11-03-ADR0035補充四與N171評估-tech-architect.md` 檔末，並更新 `/home/user/AICompany/docs/adr/0035-stock-desk-排程台同一預定執行日重複評估的決策冪等.md` 檔頭第 8 行的註記。
2. **risk-compliance-officer：** 依 E-7 第 3 點，書面確認 RC1716-D1 這處既有揭露的改變。建議轉存到 `/home/user/AICompany/work/reviews/2026-12-11-PR-E結算摘要句golden差異確認-風控.md`，比照 2026-11-04 的結算句 golden 差異確認。
3. **dev-lead：** 上面兩份檔都落檔之後，依 C-1～C-11 做一個原子 commit。commit 訊息照原定。
4. **qa-reviewer（含 Codex）：** 用 QB-12 加上 E-36 檢查，逐條核對 C-1～C-11。
5. **CEO：** 這次不需要裁示。

### 相關檔案
- /home/user/AICompany/.claude/worktrees/pr-e-summary/apps/stock-desk/backend/tests/golden/seam/approved/n168.json
- /home/user/AICompany/.claude/worktrees/pr-e-summary/apps/stock-desk/backend/tests/seam_helpers.py（:228-237、:280-328）
- /home/user/AICompany/.claude/worktrees/pr-e-summary/apps/stock-desk/backend/tests/test_playbook_today_seam.py（:132-143、:267-281）
- /home/user/AICompany/.claude/worktrees/pr-e-summary/apps/stock-desk/backend/tests/golden/seam/pre_seam_responses.json（:290-366）
- /home/user/AICompany/work/reviews/2026-11-04-ADR0035補充四釐清二-tech-architect.md（E-6、E-7）
- /home/user/AICompany/work/reviews/2026-11-04-ADR0035補充五-tech-architect.md（X-13）
- /home/user/AICompany/work/reviews/2026-11-04-N171A結算句golden差異核准-tech-architect.md（前例）
- /home/user/AICompany/work/reviews/2026-12-11-PR-E結算摘要句交件-停在golden-dev-lead.md
- /home/user/AICompany/work/reviews/2026-12-11-PR-E結算摘要句與PR-F出清版HOLDING_NOTE逐字審-RC1730至RC1746-風控.md
- /home/user/AICompany/work/reviews/2026-12-11-RC1716-1712另案裁示-RC1720至RC1728-風控.md
- /home/user/AICompany/docs/adr/0035-stock-desk-排程台同一預定執行日重複評估的決策冪等.md（:8）


---

# 修訂一（同日，納入風控 RC-1780～RC-1786；取代上方 B 節 JSON、E-35、C-1／C-7／C-10／C-11，新增 C-12～C-14）


# PR-E golden 登記裁定修訂一：納入風控 RC-1780～RC-1786

本修訂取代前一份回報中的以下部分：B 節的 JSON 片段、C 節釐清八中的 E-35，以及 D 節的 C-1、C-7、C-10、C-11（另新增 C-12～C-14）。前一份回報其餘內容不變：方案比較、E-34、E-36、Consequences、ADR-0035 檔頭的註記文字。

## 一、本次結論

- **RC-1783 已滿足，登記機制不改。** 照原裁定，RC1716-D1 追加在 `n168.json` 中 N168-D5 之後。我讀 `seam_helpers.expected_bodies`（`:280-328`）確認過，兩種套用順序都會得到同一個最終 list：
  - 先 D5 再 RC1716-D1：`[S]` → insert `[1]` → `[S, D5]` → replace `[0]`（`before` 吻合）→ `[A, D5]`。
  - 先 RC1716-D1 再 D5：`[S]` → `[A]` → insert `[1]`（`1 <= len 1`）→ `[A, D5]`。

  兩種順序的結果都恰好是 `[RC-1730-A 渲染句, N168-D5 after]` 兩個元素。D5 的 `after`、`source`、`approval`，以及 `id`、`path`、`op`，全部零 diff。所以不需要送風控。
- **`source` 改為同時指向 RC-1730 裁定檔和實際的風控確認檔。** 修訂後的 JSON 見 B′ 節。`approval` 路徑不變。
- **RC-1783 改用測試機械證明，不靠人工推演。** 新增 C-12：在 PR-E 自己的新測試檔加一支測試，斷言套用登記後這個 list 等於上述兩個元素。另外在 C-7 加一項變異：把 RC1716-D1 移到 D5 之前，T2 要維持綠燈。
- **其他條件併進同一個 commit。** RC-1781（點名回報 T2 與 I1）、RC-1784（docstring）、RC-1786（`service.py` hunk 的範圍）都已併入 C 條件。

## 二、各部門回報

### tech-architect（本人，唯讀）

#### B′. 修訂後可逐字落檔的 JSON（取代前份 B 節的片段）

插在 `n168.json` 中 N168-D5 物件之後。D5 結尾那一行 `  }` 改成 `  },`，再接上下面這段。

```json
  {
   "id": "RC1716-D1",
   "source": "風控 RC-1730-A SETTLEMENT_SUMMARY 逐字定稿（work/reviews/2026-12-11-PR-E結算摘要句與PR-F出清版HOLDING_NOTE逐字審-RC1730至RC1746-風控.md）；既有揭露改變確認與並列條件：work/reviews/2026-12-11-PR-E-golden差異確認與docstring裁示-RC1780至RC1786-風控.md RC-1780～RC-1783；方向與 golden 另行登記：work/reviews/2026-12-11-RC1716-1712另案裁示-RC1720至RC1728-風控.md RC-1723（b、g）；渲染條件：_settle_pending 中 settled 非空時輸出；登記於保管者檔依 ADR-0035 補充四釐清八 E-34",
   "approval": "work/reviews/2026-12-11-PR-E結算摘要句golden差異核准-tech-architect.md",
   "scenario": "after_exit",
   "body": "today_next_day",
   "path": [
    "settlement",
    "warnings",
    0
   ],
   "op": "replace",
   "before": "T+1 結算：依 2026-08-12 開盤價判定，成交 3 筆、未成交（MISSED）0 筆、未結算 0 筆；實際成交結果以你的券商回報為準。",
   "after": "T+1 結算：各筆指令依其預定執行日的開盤價判定，成交 3 筆、未成交（MISSED）0 筆；本次結算範圍內另有未結算 0 筆，預定執行日在範圍之外的指令不計入；實際成交結果以你的券商回報為準。"
  }
```

- `approval` 指向本裁定的轉存檔。這份修訂一要和前一份回報轉存在同一個檔案裡（附在檔末）。
- `before`、`after` 和 RC-1780 列出的兩句逐字相同；byte 層級由 C-13 把關。

#### C′. 釐清八 E-35 修訂全文（取代前份 E-35）

```
### E-35 RC1716-D1
| id | 檔 | scenario | body | path | op | 同 list 既有差異 |
|---|---|---|---|---|---|---|
| RC1716-D1 | approved/n168.json | after_exit | today_next_day | ["settlement","warnings",0] | replace | N168-D5（insert [1]） |
1. `before` 為 golden `pre_seam_responses.json:365` 原值；`after` 為 RC-1730-A 以 executed=3、missed=0、pending=0 渲染的結果（風控 RC-1781）。
2. 最終值（風控 RC-1783，required）：套用全部登記後，`after_exit.today_next_day.settlement.warnings` 恰好是 [RC-1730-A 渲染句, N168-D5 after] 兩個元素，順序固定。golden 該 list 長度為 1，D5 插在 [1] 不位移 [0]，所以本筆放在 D5 之前或之後結果都相同；仍以「本筆在 D5 之後」為準。
3. N168-D5 的 `id`、`source`、`approval`、`scenario`、`body`、`path`、`op`、`after` 零 diff。任何會改動 D5 的登記方式都不在本核准內，要送風控（RC-1783）。
4. 風控已依 E-7 第 3 點書面確認本處既有揭露的改變：`work/reviews/2026-12-11-PR-E-golden差異確認與docstring裁示-RC1780至RC1786-風控.md` RC-1780～RC-1782。
5. 實際 diff 若多出或少掉任何一處，PR 停住。
```

#### D′. 對實作的約束（修訂與新增；未列出的 C-2～C-6、C-8、C-9 不變）

- **C-1（修訂）｜一個 commit，恰好 12 個檔。** 內容是現有 11 個 staged 檔，加上 `approved/n168.json`。RC-1784 的 docstring 修正落在已經在清單內的 `wording.py`，所以檔數不變。`git show --stat HEAD` 恰好 12 個檔。
- **C-7（修訂）｜變異測試。** commit 前做，每項還原後用 `cmp` 確認和原檔相同，並列在 PR 說明：
  - (i) 拿掉 RC1716-D1 → T2 紅；
  - (ii) 把 RC1716-D1 搬到新檔 `rc1716.json`（`owner` 為 rc1716）→ T2 紅，訊息含 `shares`；
  - (iii) 把 `after` 改一個字 → T2 紅；
  - (iv)（新增，證明順序無關）把 RC1716-D1 移到 N168-D5 之前 → T2 與 C-12 的測試都維持綠。
- **C-10（修訂）｜依據檔存在才 commit。**
  - 風控確認檔已存在：`/home/user/AICompany/work/reviews/2026-12-11-PR-E-golden差異確認與docstring裁示-RC1780至RC1786-風控.md`。
  - commit 前，本裁定檔 `/home/user/AICompany/work/reviews/2026-12-11-PR-E結算摘要句golden差異核准-tech-architect.md` 必須已經存在。
  - JSON 中的路徑字串必須和實際路徑相同。
- **C-11（修訂）｜PR 說明與合併方式。** PR 說明要列出：
  - RC1716-D1；
  - 「T2 在登記前為紅，差異只在 RC1716-D1，登記後轉綠」；
  - 依據為釐清八 E-34、E-35；
  - RC-1784 第 5 點指定的句子：「兩段 docstring 只是更正敘述，常數值 diff 為 0（RC-1784）」。

  不 rebase、不 force push，以 merge commit 合併。
- **C-12（新增，RC-1783 的機械證明）｜新增一支測試。**
  - 位置：`tests/test_playbook_rc1716_settlement_summary.py`（PR-E 自己的新檔）。
  - 內容：用 `seam_helpers` 的 `load_registrations()`、`expected_bodies(golden, registrations)`，斷言 `["after_exit"]["today_next_day"]["settlement"]["warnings"] == [wording.SETTLEMENT_SUMMARY.format(executed=3, missed=0, pending=0), <n168.json 中 id 為 N168-D5 那筆的 after>]`，用 `==` 全等比較。
  - 同一支測試另外斷言：N168-D5 那筆的 `source`、`approval` 等於測試內寫死的字串，取自 `n168.json:82-83` 的現值。
  - 不得修改 `seam_helpers.py` 或 `test_playbook_today_seam.py`。
- **C-13（新增，RC-1781）｜點名回報綠燈。** 在這個 commit 上跑全套測試，並在交件中點名回報以下三支都是綠燈：
  - `test_playbook_today_seam.py::test_t2_without_the_new_keys_every_body_is_the_pre_seam_one`；
  - `test_both_are_the_ruling_verbatim`；
  - `test_every_n190_sentence_is_the_ruling_verbatim[SETTLEMENT_SUMMARY]`。

  T2 加上 I1 兩支都綠，就遞移證明了 `after` 逐 byte 等於從裁定檔重讀出來的定稿。
- **C-14（新增，RC-1784、RC-1786）｜`wording.py` 與 `service.py` 的 hunk 範圍。**
  - `wording.py` 中 `SETTLEMENT_NOTHING_PENDING`、`SETTLEMENT_UNAUTHORED_NOTE` 的 hunk 只能有 `#:` 行，值逐 byte 不變。
  - 定稿出處路徑、golden D1～D3 出處、UNAUTHORED 的回審觸發句，都還在 diff 後的檔案裡。
  - `SETTLEMENT_NO_OPEN_PRICE` 零 diff。
  - `service.py` 的 hunk 只在 `_settle_pending` 的摘要分支（約 `:1686-1694`），`plan_emergency_exit` 零 hunk。

  上述範圍由 qa-reviewer 用 `git diff` 核對，任何超出都送風控。

## 三、驗證

- 讀過風控確認檔 `:1-109`，含 RC-1780～RC-1786 全文與第 137-145 行的下一步。
- 對照前一份回報中我已讀過的 `seam_helpers.py:280-328`、`n168.json:80-93`、golden `:364-366`，逐步推演兩種套用順序，結果都是 `[A, D5 after]`。推演依據的是 `parent.insert(last, ...)` 加上 `_require(parent[last] == delta["before"])` 這段邏輯。
- 沒有執行測試。RC-1783 在實際 commit 上的證明交給 C-7 (iv) 和 C-12。
- 限制：只用 Read、Glob、Grep；沒有改任何檔案；沒有讀 `.env*`；沒有遞迴搜尋 `apps/`。

## 四、下一步

1. **coordinator：** 把前一份回報和這份修訂一依序轉存到 `/home/user/AICompany/work/reviews/2026-12-11-PR-E結算摘要句golden差異核准-tech-architect.md`；把釐清八（E-35 用本修訂版）交給 tech-writer 落檔。
2. **dev-lead：** 依 B′ 的 JSON，以及 C-1～C-14（含 RC-1784 的 docstring 修正），做一個原子 commit，並依 C-13 點名回報。
3. **qa-reviewer（含 Codex）：** 用 QB-12 加上 E-36 檢查，逐條核對 C-1～C-14 與 RC-1786 的 hunk 範圍。
4. **risk-compliance-officer：** 本機制沒有改動 D5 的任何欄位，依 RC-1783 不需要再送審。
5. **CEO：** 不需要裁示。

### 相關檔案
- /home/user/AICompany/work/reviews/2026-12-11-PR-E-golden差異確認與docstring裁示-RC1780至RC1786-風控.md（RC-1780～RC-1786）
- /home/user/AICompany/.claude/worktrees/pr-e-summary/apps/stock-desk/backend/tests/golden/seam/approved/n168.json（:80-93）
- /home/user/AICompany/.claude/worktrees/pr-e-summary/apps/stock-desk/backend/tests/seam_helpers.py（:280-328）
- /home/user/AICompany/.claude/worktrees/pr-e-summary/apps/stock-desk/backend/tests/test_playbook_rc1716_settlement_summary.py（C-12 的新增位置）
