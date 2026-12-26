# 區間預測紀錄帳：計算與 golden 交件

- 審查者／交件者：dev-lead
- 日期：2026-12-26
- 轉存：coordinator，逐字轉存 subagent 最終回報

---

## 實作摘要
區間預測紀錄帳的第一個 commit「計算與 golden」已完成並 commit，未 push、未合併，待 qa-reviewer 審查。1,987 個預測日全部重算，與研究結果的差異都在容差內。沒有動到資料表、job、API、scheduler 或 `apps/stock-desk/README.md`。

- worktree：`/home/user/AICompany/.claude/worktrees/agent-a3d9cfc9b34634ca8`
- 分支：`feat/return-range-ledger`（起點 `ebe18b30`，即 `origin/product/stock-desk` 最新）
- commit：`a16d7c76cfd1bda82b29808fcb07fcda3f01e3ae`

**commit 署名與您的指定不同**：您指定 `Claude Fable 5.2`，但本 session 的系統署名規則是 `Claude Opus 5.6`，也是我實際執行的模型，所以我用後者。`Claude-Session` 行照您給的。

## 變更檔案（全部新增，位於 worktree 的 `apps/stock-desk/backend/`）
- `app/return_range/__init__.py`：只有 docstring。
- `app/return_range/methods.py`：三個方法與 `interval_score`，純函式。
- `tests/fixtures/return_range/`：兩個 CSV，以及寫有來源與產生指令的 `README.md`。CSV 就是執行該指令產生的。
- `tests/test_return_range_golden.py`、`test_return_range_methods.py`、`test_return_range_boundaries.py`。

## Golden 比對
- 列數：收盤 2,306 列，golden 1,987 列，都與任務單相符。
- 預測日清單、到期日、`hit_C`／`hit_A`／`hit_B` 全部相同。
- 與 CSV 的最大差異是 0.00049997 個百分點（容差 0.000501），來自 CSV 只保留三位小數：

| 欄位 | 最大差異 |
|---|---|
| y | 0.00049969 |
| lo_C / hi_C | 0.00049997 / 0.00049978 |
| lo_A / hi_A | 0.00049997 / 0.00049846 |
| lo_B / hi_B | 0.00049977 / 0.00049987 |

- 另外用一次性腳本（未 commit）直接對照 `range_lib.py`：1,987 日三個方法的上下緣與 Winkler 分數差異都是 0。分段平均 Winkler 與 `results.json` 相差不到 4e-15。

**Fixture sha256**
- `taiex_close_20170703_20261215.csv`：`3b6d8a835dbd8264e8561b8e303b4af9994c0cdcb04e41b13f0ae3ea260b0481`
- `golden_h5_80_taiex.csv`：`cff0b6fc66212798540af9cec4ea6e369736b24664d1531a1ebc03a238b81106`

測試先把 CRLF 換成 LF 再算雜湊，因為 Windows checkout 可能改換行，而 `.gitattributes` 沒有涵蓋 csv。

## 驗證結果
- `uv sync --frozen`：成功；`uv.lock` 零差異。
- `ruff check .`：通過。
- `ruff format --check .`：587 檔都已符合格式。
- `mypy app tests scripts/replay_eval`：574 檔無問題。
- `pytest -k "return_range or forecast_gate or boundar"`：465 passed、1 個 warning（starlette 的 deprecation）。
- 另跑 C-15、import graph、hindsight、research isolation 四個掃描測試檔：104 passed。
- 全套測試依指示沒有跑。

不偷看未來的測試用 62 個預測日（抽 60 個，加頭尾兩個）。把波動改成偷看 t+5 時，兩項檢查在每一個預測日都會失敗，代表檢查有效。

## 任務單與研究腳本不一致之處
1. **缺值**：研究的 `targets()` 會用 `nan_to_num` 把中間缺的報酬當成 0。`intervals_at` 改為遇到 t 以前的非有限值就拋 `ValueError`；`log_returns` 對非正或非有限的收盤也一樣。正常資料的結果不變。
2. **alpha**：任務單寫 0.2，研究用 `1 - 0.80`，浮點值略有不同。我照研究寫法。
3. **樣本邊界**：250 筆門檻實際只由 B 決定，因為 B 有 60 日暖身。三個方法要同時算得出來，所以 B 剛好 250 筆時，C 和 A 已有 310 筆。C／A 自己的 249／250 邊界無法由 `intervals_at` 觀察到，測試鎖定的是 B 的邊界（t=313 回 `None`，t=314 有結果）。
4. **`sigma` 參數**：研究的 `forecast_at` 可由外部傳入，任務單的介面沒有。偵測有效性的測試改用 monkeypatch 注入。

## 下一個 commit 前要先裁定
- **API 範圍衝突**：RC-2267 第 3 點規定這一批不開 API 路由，但 ADR-0050 草稿 D-7 與任務單第 6 節都包含 API。請 tech-architect 修正。
- **合併前條件**：RC-2267 第 7 點要求合併前有證交所與產品資料來源的同日收盤、區間比對，任務單的驗收條件沒有列入。

## 已知限制
- 既有的 `tests/fixtures/README.md` 寫「全部 fixture 皆為合成範例」，與這兩個真實資料檔不符。我在新的子目錄 `README.md` 註明了例外，沒有改原檔。
- 等價只在證交所官方資料上驗證過，Yahoo 資料未驗證。
- `boundaries` 測試只涵蓋現階段成立的規則；「INSERT 只在 `store.py`」等要隨後續模組補上。
