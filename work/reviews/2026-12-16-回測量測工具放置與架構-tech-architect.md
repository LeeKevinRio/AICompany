# 回測量測工具放置與架構確認

- 審查者：tech-architect
- 日期：2026-12-16
- 轉存：coordinator，逐字轉存 subagent 最終回報

---

## 1. 本次結論

- **3.1 放置位置：有條件接受** `apps/stock-desk/backend/scripts/replay_eval/`。放在 main 或根目錄 `tools/` 會違反章程裡「main 不綁產品」的規定。放進 `app/` 會跟著 wheel 打包出去，等於改了產品。這兩條都不行，所以這個位置是對的。但有兩處要修（見約束 C1～C6）：
  - 規格寫的 `python -I scripts/replay_eval/run.py` 在多檔套件下會壞。
  - CI 的 mypy 目前沒有涵蓋 `scripts/`。
- **3.2 跨版本用 `git archive`：機制可以接受，但第一版不做。** 第一個試驗的 A、B 用的是同一個 `product_ref`（規格 2.2 表），根本用不到跨版本。真正有風險的是規格沒提到的「預設 HEAD 時直接在同一個 process 裡 import 工作區」這條路，它會讀到還沒 commit 的內容。第一版只支援「乾淨的 HEAD」；`product_ref ≠ HEAD` 直接拒絕執行。
- **3.3 ADR：第一版不需要。** 理由在第 2 段。要等開始做跨版本執行時，才開一則最小 ADR。

## 2. 各部門回報

- **tech-architect（本人）**：讀過的檔案有：規格全文、`apps/stock-desk/backend/pyproject.toml`、`scripts/drawdown_rule_diff.py`、`tests/test_drawdown_rule_diff.py`（import 方式）、`tests/conftest.py`（前段）、`app/advice/loader.py`（`load_rules`、`load_default_rules`）、`app/dividends/adjust.py`（檔頭的邊界說明）、`.github/workflows/stock-desk.yml`、`docs/adr/0020-…`、ADR-0001 模板、`.git/HEAD`（目前在 `product/stock-desk`）。沒讀 `.env*`，沒碰 `*.db`，沒有遞迴搜尋 `apps/`。另外用 Glob 找 `.gitattributes` 兩次都逾時，所以 export-ignore 的情況沒查到（約束 G5 會處理）。

**方案比較（放置位置）**
| 方案 | 優點 | 缺點／風險 |
|---|---|---|
| A. `backend/scripts/replay_eval/`（quant 提議，**採用**） | 不進 wheel（`packages=["app"]`）；共用 `.venv`；CI 的 ruff 與 pytest 本來就會跑到；有 `drawdown_rule_diff` 先例 | 先例是單檔，用 `spec_from_file_location` 載入，多檔套件要另定 import 方式；`mypy app tests` 不會直接檢查 scripts |
| B. `backend/app/eval/` | 型別檢查和覆蓋率自動涵蓋 | 進 wheel、成為產品的一部分，違反「不改產品」，**否決** |
| C. `apps/stock-desk/research/` 獨立 pyproject | 依賴隔離 | 要多一套環境和一個 CI job，3 天做不完，**不採用** |
| D. `work/research/` 下的腳本 | 零耦合 | CI 不跑，產品一改壞也不會亮紅燈，失去「固定工具」的意義，**否決** |

**方案比較（跨版本執行）**
| 方案 | 優點 | 缺點／風險 |
|---|---|---|
| a. 同一個 process import 工作區（規格裡 ref=HEAD 的做法） | 簡單 | **會讀到還沒 commit 的改動**，manifest 卻只記 HEAD 的 sha，結果無法重現 |
| b. `git archive <sha>` 解壓到暫存目錄，子程序執行（**之後採用**） | 只讀 git 物件庫，不讀工作區、不動 index 和 worktree | (1) editable install 的 `.pth` 會讓子程序裡的 `import app` 載到**工作區**的版本，這個錯誤不會報出來；(2) 新版工具的 replay 程式去呼叫舊版 app，API 可能已經變了；(3) 舊版的依賴與目前 `uv.lock` 可能不同；(4) CI 的 `actions/checkout@v4` 預設是淺層 clone，沒有歷史 commit；(5) `.gitattributes` 的 export-ignore 可能漏掉檔案 |
| c. `git worktree add --detach` | 隔離 | 會改 `.git/worktrees`，crash 後留下殘骸，**不採用** |
| d. 各版本各自產出卡片檔，再拿兩份檔案比較（日後可考慮） | 工具和 app 來自同一個 commit，沒有 API 漂移 | 工具加入之前的版本沒辦法用；交給日後的 ADR 再評估 |

**為什麼第一版不需要 ADR**：
- 不改 `app/`，不影響產品行為。
- 依賴方向是 scripts → app，只有一個方向，有先例（drawdown_rule_diff 也沒開 ADR）。
- 下面列的約束可以逐條檢查，記在 `work/` 的任務單就夠了。
- 「每次改規則都要量一次」是流程規則，應該寫進 `backtest-protocol` skill，不是架構決策。

**什麼時候要開 ADR**：開始實作 `product_ref ≠ HEAD` 的時候。最小範圍只需要定四件事：
1. 跨版本執行要用方案 b 還是 d。
2. 子程序的隔離與環境設定。
3. 依賴不一致時拒絕執行。
4. `result.json` 的 `schema_version` 怎麼升版。

與既有 ADR 都不衝突，也沒有要取代哪一則。

**對實作的約束（qa 可逐條檢查）**

位置與依賴：
- **C1**：`app/` 的任何檔案都不得 import `scripts`（grep `scripts` 為空）；`git diff --stat <base>.. -- apps/stock-desk/backend/app` 必須為空。
- **C2**：只有 `replay_*.py`、`checks.py`、`paths.py`（為了做 V6 parity）可以 import `app.*`；`stats.py`、`compare.py`、`report.py` 一律不得 import `app.*`，也不得 import pandas 以外的產品模組。這條用 AST 測試檢查，和 T12 放在一起。
- **C3**：觀察窗不得寫死 540，必須從產品常數 import（ADR-0020，和先例用的 `DEFAULT_LOOKBACK_DAYS` 一致）。
- **C4**：執行方式改成在 `apps/stock-desk/backend` 下執行 `uv run python -m scripts.replay_eval.run`。原因是加了 `-I` 之後，腳本所在目錄和 cwd 都不會放進 sys.path，套件內的檔案互相 import 會失敗。原始資料都用 `json` 讀，不會執行任何程式碼，所以不需要 `-I`。
- **C5**：在 `stock-desk.yml` 的 mypy 步驟加上 `scripts/replay_eval`（由 dev-lead 修改）。`--cov=app` 的 90% 門檻不受影響。測試的 bootstrap 次數要壓到很小（例如 200），避免 CI 變慢。
- **C6**：程式碼裡不得寫死任何指向 `work/` 的預設路徑，`--raw-dir` 和 `--out-dir` 必須明確傳入。`--out-dir` 如果在 `apps/` 底下，或已經存在而且不是空目錄，就拒絕執行。
- **C7**：`[project].dependencies` 不新增任何套件。

可重現性（第一版）：
- **R1**：版本設定檔裡的 `product_ref` 在執行時要解析成完整的 sha 寫進 manifest。不等於 HEAD 時，以「不支援」結束（建議另訂結束碼 3，表示前置條件被拒，和閘門失敗的 2 分開）。
- **R2**：`git status --porcelain -- apps/stock-desk/backend` 不為空時拒絕執行。工具本身的檔案也算在內。
- **R3**：manifest 要記錄 `--prereg` 檔案的 sha256，以及最後一次修改它的 commit 和時間，證明事先宣告比執行更早。
- **R4**：`summary.md` 的範本抽成獨立檔案，sha256 用測試釘死。這樣「風控核定後改一個字就要重審」才有機制擋得住。

日後跨版本（寫進日後 ADR，現在先列出）：
- **G1**：先用 `git rev-parse --verify <ref>^{commit}` 解析出 sha 再傳下去；用參數列表、不用 shell；開頭是 `-` 的 ref 一律拒絕。
- **G2**：解壓用 Python `tarfile`，設 `filter="data"`，暫存目錄用完就刪。
- **G3**：子程序把解壓目錄插到 sys.path 最前面之後，要斷言 `app.__file__` 確實在解壓目錄裡，否則中止。
- **G4**：環境變數用白名單，不帶任何 `STOCK_DESK_*` 和祕密。子程序同樣要裝 `.env*` / `*.db` 防護。
- **G5**：ref 的 `pyproject.toml` / `uv.lock` 和 HEAD 不同時拒絕執行。解壓後的檔案清單要和 `git ls-tree -r <sha>` 一致，用來偵測 export-ignore 漏掉的檔案。
- **G6**：CI 測試只能用 `tmp_path` 裡 `git init` 出來的臨時 repo，不得依賴 repo 歷史。

模組切分（3.2）的修改：
- 把 `variants.py` 拆成兩個：`variants.py` 只做純設定解析，跨版本執行另放 `ref_runner.py`，延後實作。
- `replay_*` 和分析層之間只用「逐日卡片表＋報酬序列」交接，分析層不知道卡片是從哪個版本產生的。
- B 版本的還原建議一律走產品的 `back_adjust_bars`：近似因子也把 `ref_est` 包成 `DividendEvent` 傳進去。工具自己寫的還原只用在 V6 parity 比對，避免以後 ADR-ε 落地時出現兩套口徑。
- 另外提醒：`adjust.py` 檔頭寫明「還原價是量測用的工具，不得流進估值和風險計算」。工具把還原價餵給建議引擎只在離線量測的情境下合理。這條規則的保障就是 C1（`app/` 不得 import 這個工具）。

## 3. 驗證

- 第 1 段的判斷都是讀碼得出的：
  - `pyproject` 的 `packages=["app"]`。
  - CI 是 `mypy app tests`、`--cov=app`、`checkout@v4` 沒設 fetch-depth。
  - 先例的測試用 `spec_from_file_location` 載入單一檔案。
  - `load_default_rules` 每個 process 只解析一次，代表同一個 process 裡不可能同時載入兩個版本的 app。
- `-I` 與 editable `.pth` 的行為是依 Python 3.11 以後的語意推論，**沒有實際執行**。dev-lead 實作時要用 C4 和 G3 的斷言實測。
- `.gitattributes` 有沒有 export-ignore 沒查到（Glob 逾時），由 G5 在執行時檢查。
- CEO 不需要親自驗證。

## 4. 下一步

1. dev-lead 依 C1～C7、R1～R4 實作第一版（只支援乾淨的 HEAD）。工時應該會比 3 天少，因為跨版本執行移出去了。
2. qa-reviewer 審查時，把 C1、C2、C4、R2 加進檢查清單。
3. 等到真的要比較不同產品版本時，再由 tech-architect 出跨版本執行的 ADR（G1～G6，加上方案 b 和 d 二選一），交給 tech-writer 落檔。

其他部門（product-manager、devops-sre、risk-compliance-officer 等）：本次沒有參與（純架構評估）。
