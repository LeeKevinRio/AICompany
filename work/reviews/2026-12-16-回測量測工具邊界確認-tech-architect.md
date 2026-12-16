# 回測量測工具邊界確認（C1／C2）

- 審查者：tech-architect
- 日期：2026-12-16
- 轉存：coordinator，逐字轉存 subagent 最終回報

---

## 1. 本次結論

**判定：PASS。** 兩處改動都沒有違反 C1、C2，也沒有違反 C4、C5、C7。但 `test_import_graph.py` 的修改有一個小缺口，合併前要補（RQ1）。另外有兩項確認要在合併前完成（RQ2、RQ3）。

- **`scripts/__init__.py`：不會讓 app 多出 import scripts 的能力，也不改既有 scripts 的執行方式。**
  - 不會打包出去：wheel 由 hatch 打包，設定是 `packages = ["app"]`（`pyproject.toml:37-38`），加了 `__init__.py`，`scripts` 一樣不進 wheel。
  - app 能不能 import scripts，原本就一樣：加之前，只要 backend 在 sys.path 上，`scripts` 本來就能以 PEP 420 namespace package 被 import（pytest 能 `from scripts.replay_eval import …` 就是這個原因）。加之後只是從 namespace package 變成 regular package，app 並沒有多出新的 import 能力。擋住 app 依舊靠守門測試和 C1。
  - 既有 scripts 的執行方式不變：既有腳本都用 `python [-I] scripts/xxx.py` 直接執行檔案。Grep 結果顯示，`replay_eval` 以外沒有任何檔案 `import scripts.*`，所以 `__init__.py` 在這些腳本執行時根本不會被載入。`pipeline_acceptance_real.py` 仍然只插入 backend（`:65-66`），檔案內容沒變。
  - 副作用：`scripts` 變成 regular package 後，不會再和 repo 根目錄的 `scripts/`（namespace）合併。這讓模組名更明確，屬於正面影響。
  - 檔案內容只有一行 docstring，沒有 import，也沒有副作用。
- **`test_import_graph.py`：import 陳述式這條路沒有被削弱；字串路徑這條路有小幅削弱，要補。**
  - 加強的地方：字串開頭是 `scripts/` 也會命中。舊版只看檔名，新版連前綴都檢查。
  - 沒變的地方：`import scripts…`／`from scripts…`、頂層腳本的檔名（含 `pipeline_acceptance_real`，也就是 ADR-0030 K-11 的對象）、沒有 `__init__.py` 的子目錄 `n207_preflight/run_preflight`，都照樣擋得住。
  - 削弱的地方：子套件內部檔名（`compare`、`run`、`report` 等）從名單拿掉後，字串路徑如果**不是以 `scripts/` 開頭**，就不會再被抓到。例如 `"../scripts/replay_eval/run.py"`、絕對路徑，或 pathlib 一段一段拼成的 `ROOT / "scripts" / "replay_eval" / "run.py"`。舊版會以檔名 `run` 命中，新版會漏掉。
  - 判斷：撞名是真的（`app/forecast/report.py:482`、`:501` 的 CLI 子命令 `"compare"`）。而且照舊邏輯，`__init__` 和 `report` 都會進名單，誤報無法避免，所以縮小名單本身是合理的。但缺口要用「子套件目錄名」補回來，不能只靠縮名單。
- **「只有 `replay_advice`、`checks`、`paths` import app」：成立。**
  - `paths.py:29-31` 在檔案開頭 import。
  - `replay_advice.py:31`（只在 TYPE_CHECKING 下）、`:43`、`:59`、`:69`、`:78`、`:85`、`:127-130` 是函式內延遲 import。
  - `checks.py:272`、`:317` 是函式內延遲 import。
  - `stats`、`compare`、`report`、`factors`、`twse_raw`、`variants`、`guard`、`run` 都沒有直接 import `app`。
  - `compare` → `stats`、`factors`，`report` → `compare` 這兩條遞移鏈上也沒有任何 app 模組，所以 C2 連遞移 import 都成立。
  - `run.py` 是經由 `replay_advice` 間接用到 app，這是協調層本來就會有的依賴，不違反 C2。
  - 沒有 `importlib`、`__import__`、`run_path` 之類的動態 import。`guard.py:28` 的 `"app.forecast"`、`"app.outlook"` 是檢查 RC-130 用的前綴字串，不是 import。
- **CI 的 mypy 改動恰當。** 只改了一行，現在是 `uv run mypy app tests scripts/replay_eval`（`.github/workflows/stock-desk.yml:37`），符合 C5。pytest 那行的 `--cov=app --cov-fail-under=90` 沒有動。

**required 清單（合併前要完成）**

- **RQ1（dev-lead）**：把子套件目錄名補回守門。做法：用 `{d.name for d in SCRIPTS_ROOT.iterdir() if (d / "__init__.py").is_file()}`（目前是 `{"replay_eval"}`）建一個集合，以下兩種情況都算命中：
  - (a) Import／ImportFrom 的第一段是子套件名；
  - (b) 字串常數用 `/` 和 `.` 切開後，任何一段等於子套件名。

  teeth 測試至少補三條：`"../scripts/replay_eval/run.py"`、pathlib 拼接的 `"replay_eval"` 那一段、`import replay_eval.run`。如果 `replay_eval` 在 app 裡也撞名，回報給我，不得再縮小名單來解決。
- **RQ2（coordinator）**：合併進 `product/stock-desk` 之前，確認 ADR-0030 補充六第 6 點 (d) 的 G..M 視窗已經結束（CG-2 PR 已合併）。如果還沒合併：依補充六附記四 Q-2、Q-7，backend 底下 `app/` 以外的新檔（包括 `scripts/__init__.py` 和整個 `replay_eval/`）都歸不進類 0，管線驗收的通過會失效。CG-2 的狀態我沒有查證。
- **RQ3（qa-reviewer）**：親自確認以下兩件事。我是唯讀角色，沒有執行 git，也沒有讀這個測試檔：
  - `git diff 81687c74..HEAD -- apps/stock-desk/backend/app` 是 0 行（C1）；
  - `tests/test_replay_eval_boundaries.py` 的 C2 AST 檢查涵蓋 stats、compare、report 的遞移 import。

**suggested（不擋合併）**

- S1：加一條測試，用 AST 確認 `scripts/__init__.py` 只有 docstring，避免日後有人在裡面加 import 或副作用。

## 2. 各部門回報

- **tech-architect（本人）**：唯讀邊界確認，讀了下列檔案：
  - 我先前的條件檔、dev-lead 交件說明。
  - worktree 裡的 `scripts/__init__.py`、新版 `tests/test_import_graph.py`；主 checkout 的舊版 `tests/test_import_graph.py`（用來對照差異）。
  - `stock-desk.yml` 的 mypy 段落、`pyproject.toml`。
  - `replay_advice.py:25-94`。
  - ADR-0030 的 K-11、補充六、附記四。

  另外用 Grep 查了：`scripts/replay_eval/*.py` 的全部 import 與動態 import、`scripts/` 底下的 `sys.path` 和 `from scripts` 用法、`app/forecast/report.py` 裡的 `compare`（確認撞名來源）。

  方案比較（mypy 模組名問題怎麼解）：

  | 方案 | 優點 | 缺點 | 風險 |
  |---|---|---|---|
  | A. 加 `scripts/__init__.py`（**採用**） | 改動最小；模組名和 tests 的 import 一致 | 改變了舊測試「scripts 不是 package」的前提，守門測試必須跟著調整 | 守門可能出缺口，由 RQ1 補 |
  | B. 在 `[tool.mypy]` 加 `explicit_package_bases` | 不新增檔案 | 這是全域設定，app 和 tests 的模組對應都會受影響 | 波及範圍比 A 大，**不採用** |

  與既有 ADR 不衝突，不需要新開 ADR。RQ2 是合併時機的前置條件，不是架構衝突。
- 其他部門（product-manager、devops-sre、risk-compliance-officer、data-engineer、quant 等）：本次沒有參與（純架構邊界確認）。

## 3. 驗證

- 以上都是讀碼和 Grep 的結論，**沒有執行任何指令**（沒跑 pytest、mypy，也沒跑 git）。
- C1 的 app diff 為 0、全套測試 13,182 passed、mypy 全綠，都引用 dev-lead 的交件說明，我沒有重驗，由 RQ3 交給 qa 親自確認。
- 「editable `.pth` 讓 backend 在 sys.path 上」是依 hatch 預設行為推論的，沒有實際檢查 venv。不過 pytest 能 import `scripts.replay_eval`，已經證明 namespace package 這條路在加 `__init__.py` 之前就存在。
- worktree 可能正在改第二輪，以上結論以我讀到的當下狀態為準。
- 遵守事項：沒讀 `.env*`，沒碰 `*.db`，沒有遞迴搜尋 `apps/`。只在 `scripts/` 和 `scripts/replay_eval/` 兩個目錄 Grep，加上上面列出的單一檔案。
- CEO 不需要親自驗證。

## 4. 下一步

1. dev-lead 第二輪依 RQ1 補守門和 teeth 測試，跑 `tests/test_import_graph.py`，確認 app 沒有誤報。
2. qa-reviewer 審查時，把 RQ1、RQ3 加進清單（含 Codex 第二意見）。
3. coordinator 合併進 product 之前完成 RQ2。如果 CG-2 PR 還沒合併，這個分支要等它合併後才能合併。

相關路徑：
- /home/user/AICompany/.claude/worktrees/agent-aab47a0fa51b6d593/apps/stock-desk/backend/scripts/__init__.py
- /home/user/AICompany/.claude/worktrees/agent-aab47a0fa51b6d593/apps/stock-desk/backend/tests/test_import_graph.py
- /home/user/AICompany/.claude/worktrees/agent-aab47a0fa51b6d593/.github/workflows/stock-desk.yml
- /home/user/AICompany/.claude/worktrees/agent-aab47a0fa51b6d593/docs/adr/0030-stock-desk-預測紀錄帳核心-最小記錄器.md
- /home/user/AICompany/work/reviews/2026-12-16-回測量測工具放置與架構-tech-architect.md
