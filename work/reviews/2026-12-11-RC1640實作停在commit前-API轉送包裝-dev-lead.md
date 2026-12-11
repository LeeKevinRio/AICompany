# RC-1640 實作停在 commit 前（API 轉送包裝）

- 審查者：dev-lead
- 日期：2026-12-11
- 轉存：coordinator，逐字轉存 subagent 最終回報

---

## 本次結論

**我停在 commit 前，依任務第 4 點觸發條件回報。commit 數為 0，worktree 已還原乾淨。**

觸發原因是 `load_bars` 和 index 兩個載入器都不會把新句「單獨」原樣往 API 送。新句字面本身沒被改，但前面會被接上該層的無資料句和「來源回報：」，所以 G-12 要求的 `reason == NEW` 逐字相等在 API 層不可能成立。我實測 `/api/bars` 拿到的 reason 是：

> TW 2330 在指定區間內沒有可用的日線資料（主來源、備援與快取皆無）。來源回報：本機尚無此標的的日線資料，這次向來源取得資料也未成功。

這樣算不算 RC-1645 第 6 點（「在這句旁邊加上…字」「改寫」），要由 risk-compliance-officer 裁定。依照指示我沒有 commit。

實作和測試其實都已完成，也全部驗證過：全套 12201 passed，覆蓋率 97.82%，三組變異都抓得到。我把它們存成兩個 patch，裁定後可直接套用：
- `/tmp/claude-0/-home-user-AICompany/3f76d891-50d3-55e1-b39d-925b8a90241a/scratchpad/rc1636/01-fix-service.patch`：`service.py` 加上 `test_us_market_chain.py` 的連帶更新。預計 commit：`fix: 各層取得未成功且無快取時補上原因句（RC-1640）`
- `/tmp/claude-0/-home-user-AICompany/3f76d891-50d3-55e1-b39d-925b8a90241a/scratchpad/rc1636/02-test-guards.patch`：G-4 補強加上新守衛檔。預計 commit：`test: 補上無快取原因句守衛測試 G-1～G-11（RC-1644）`
- 兩份我都在起點 `e4d77009` 上跑過 `git apply --check`，可以乾淨套用。

## 各部門回報

### dev-lead

**一、停下的項目（要送 risk-compliance-officer）**

1. **`load_bars` 怎麼轉送**（`app/services/market.py`，只讀未改）
   - :147 `load_bars` 依服務回傳分三支：
     - **有 bars**（:211）：`reason=result.reason`，原樣轉送。
     - **無 bars 且 `rejection` 有值，即 W-d**（:173-187，:186）：`reason=result.reason`，原樣轉送。
     - **無 bars 且 `rejection is None`**（:188-198，:195）：`with_provider_reason(NO_BARS_REASON.format(...), result.reason)`。這就是新句會走的那一支。
   - `with_provider_reason`（:52-65）的組法是 `f"{base}{PROVIDER_REASON_PREFIX}{provider_reason}"`。
     - `NO_BARS_REASON` 在 :46：「{market} {symbol} 在指定區間內沒有可用的日線資料（主來源、備援與快取皆無）。」
     - `PROVIDER_REASON_PREFIX` 在 :49：「來源回報：」
   - `app/api/bars.py` 用的就是 `load_bars`：:102 `reason=loaded.reason`，:104 `data=data_meta(loaded.meta())`。所以同一段組合字串會在回應裡出現兩次，一次在頂層 `reason`，一次在 `data.reason`。
   - 結論：新句會以**完整、未截斷、未改字**的子字串送到 API，但前面一定接著 `NO_BARS_REASON` 加「來源回報：」。

2. **`index.py` 怎麼轉送**（只讀未改）
   - `IndexSeriesService.get_daily_bars`（:206-211）只改 status，reason 原樣保留。
   - `load_index_series` 的無資料分支（:262-275，:272）和 `load_market_benchmark`（:387-399，:395）也都走 `with_provider_reason`，前面接的是 index 自己的 `NO_BARS_REASON`（:81）：「指數 {series_symbol} 在指定區間內沒有可用的日線資料（來源與快取皆無）。」
   - 有 bars 的分支（:287、:409）原樣轉送。
   - 實測 benchmark 拿到的 reason 是：「指數 ^TWII 在指定區間內沒有可用的日線資料（來源與快取皆無）。來源回報：本機尚無此標的的日線資料，這次向來源取得資料也未成功。」

3. **需要風控裁定的點**
   - (a) G-12 的逐字相等不可能成立。要嘛把條件改成 `reason.endswith(PROVIDER_REASON_PREFIX + NEW)`（或 `NEW in reason`），要嘛要求 `load_bars` 和 index 載入器對這句改成原樣轉送。後者要改 `market.py` 和 `index.py`，不在本次授權內，而且會碰到 ADR-0024 D-7 (7)(iii)。
   - (b) 組合後的字串，前半「沒有可用的日線資料（…快取皆無）」和新句前半「本機尚無此標的的日線資料」意思重複。前半還帶著 RC-1641 刻意避開的「可用」。
   - (c) index 情境下，「指數 ^TWII …。來源回報：本機尚無**此標的**…」裡的「此標的」，可能被讀成使用者正在看的個股或 ETF。
   - 先例：已核可的 `COOLDOWN_NO_CACHE_REASON` 在同一支、同樣被這樣包裝（TA5 R-57），這可以作為接受包裝的論據。
   - 另外要更正我先前那份查證第 4 點：`/api/bars` 改動前的 reason **不是 None**，而是只有 `NO_BARS_REASON` 那一句。RC-1631「畫面只剩資料不足」的成因，應該是前端沒顯示 reason，不是後端給了 None。

**二、實作摘要**（在 patch 裡，未 commit）
- `app/data/service.py`：
  - 新增常數 `NO_CACHE_FETCH_FAILED_REASON`，字面照 RC-1640 逐字寫入（全形逗號、全形句號），上方加了指定的核可註解。
  - 只改 `_fall_back_to_cache` 的空回傳：`reason=(NO_CACHE_FETCH_FAILED_REASON if (combined is None and refusal is None) else combined)`。不串接，不經過 `_combine_reasons`。
  - docstring 補一句說明。
- `tests/test_us_market_chain.py`：既有的 `test_a_silent_provider_produces_no_invented_reason` 原本斷言 `reason is None`，和 RC-1640 的裁定直接衝突。改成斷言 `reason == NEW` 加 `rejection is None`，docstring 註明依據 RC-1640，而且仍然不寫出原因。
- 沒有動任何其他已核可的常數字面，沒有碰前端。

**三、G-1～G-11 逐項對照**（測試都在 `tests/test_service_no_cache_reason.py`，G-4 除外）

| 項目 | 測試 |
|---|---|
| G-1 逐字 | `test_g1_the_sentence_is_the_rc1640_wording_verbatim` |
| G-2 前綴（三句） | `test_g2_the_three_no_data_sentences_share_one_prefix` |
| G-3 形式 | `test_g3_the_sentence_is_one_closed_sentence_without_placeholders`；`test_g3_the_sentence_guesses_no_cause_and_promises_nothing`（12 個禁字各跑一次） |
| G-4 主路徑 6 項 | `tests/test_service.py::test_all_providers_fail_and_no_cache_returns_unavailable`，補上 `source`、`rejection`、`reason` 三項斷言 |
| G-5 有原因句不疊加 | `test_g5_a_rung_that_states_a_reason_keeps_it_and_nothing_is_added`；`test_g5_an_unexpected_error_keeps_its_own_sentence_and_nothing_is_added`（:941 非預期錯誤） |
| G-6 W-c' | `test_g6_a_w_c_prime_without_a_sentence_carries_no_reason`；`test_g6_a_w_c_prime_with_a_sentence_carries_only_that_sentence` |
| G-7 盤中濾空 | `test_g7_a_rung_whose_only_bar_is_still_trading_gets_the_sentence` |
| G-8 回歸三組 | `test_g8_silent_rungs_with_a_cache_still_say_the_cache_is_served`；`test_g8_a_second_click_inside_the_cooldown_gets_the_cooldown_sentence`；`test_g8_a_cache_only_miss_still_says_no_source_was_asked` |
| G-9 index scope | `test_g9_the_index_scope_gets_the_sentence_when_every_rung_was_silent` |
| G-10 真實 TW adapter | `test_g10_the_real_tw_ladder_failing_without_a_cache_gets_the_sentence[offline / unknown / no-token]`，用 MockTransport；token 用 monkeypatch 設假值或刪除 |
| G-11 靜態 | `test_g11_fall_back_to_cache_has_exactly_one_caller_in_get_daily_bars`（字串計數 = 1，AST 確認呼叫點在 `get_daily_bars` 內）；`test_g11_the_sentence_is_defined_once_and_used_once_in_product_code`（`app/` 全部 .py 只有 `data/service.py` 命中 2 次；AST 確認模組層定義 1 次，引用 1 次且在 `_fall_back_to_cache` 內） |
| G-12（選做） | **未做**。照現況必然失敗，正是上面停下的原因。觀察用腳本放在 `/tmp/claude-0/-home-user-AICompany/3f76d891-50d3-55e1-b39d-925b8a90241a/scratchpad/rc1636/test_rc1636_forwarding.py`，未進 repo |

**四、index scope 的處理**
- 判斷 index **應該補**這句，和 :1043 有快取時、冷卻句在 index 路徑的用法對稱。我用 G-9 明確表態，斷言 `reason == NEW` 且 `rejection is None`，沒有靜默排除。
- 但 index 載入器的包裝會讓「此標的」可能有歧義，見第一節 3 (c)，一併請風控看。
- index 的 W-c' 與 mismatch 在 :426 改走 `_refused_answer`，不受這次改動影響。

**五、RC-1645 其他條件自查**
- 第 3、4 點：沒有觸發，G-11 鎖住。
- 第 5 點：TW 階梯裡 TWSE、TPEx 一定會發出請求（`deps.py` :126-127）。US 缺 key 時 Alpha Vantage 會帶原因句，所以不會走到新句。沒有觸發。
- 第 7 點（畫面同時出現「資料來源：none」）：API 的 `data.source` 確實是 `"none"`，畫面上會不會出現要靠 qa-e2e 確認。

## 驗證

以下都是套用兩個 patch 後，在 `apps/stock-desk/backend/` 跑的。venv 放在 scratchpad（`UV_PROJECT_ENVIRONMENT`），`COVERAGE_FILE` 也指向 scratchpad。

- `uv sync --frozen`：成功。
- `uv run ruff check .`：All checks passed!
- `uv run ruff format --check .`：550 files already formatted。
- `uv run mypy app tests`：Success: no issues found in 538 source files。
- `uv run pytest --cov=app --cov-fail-under=90`：
  - **12201 passed，2 xfailed**，34 warnings，耗時 23 分 18 秒。
  - TOTAL 覆蓋率 **97.82%**，門檻 90% 已達；`app/data/service.py` 99%。
  - 第一輪全套（還沒寫新測試時）抓到 1 條既有測試失敗：`test_us_market_chain.py::test_a_silent_provider_produces_no_invented_reason`。已依 RC-1640 更新，見上面實作摘要。
- repo 根目錄 `python3 scripts/validate_agents.py`：OK（15 個 agents 全數通過）。
- **變異驗證**：每組都跑 5 個相關測試檔共 148 條，做完逐一還原，並用 diff 確認與備份相同。
  - 拿掉 `refusal is None`：只有 `test_g6_a_w_c_prime_without_a_sentence_carries_no_reason` 變紅。
  - 「也」改成「亦」：只有 `test_g1_the_sentence_is_the_rc1640_wording_verbatim` 變紅。
  - 新增第二個 `self._fall_back_to_cache(` 呼叫：G-11 的 `test_g11_fall_back_to_cache_has_exactly_one_caller_in_get_daily_bars` 變紅。
  - 還原後 148 passed。
- **最終狀態**：
  - `git status --short` 為空，HEAD 仍是 `e4d77009`。
  - repo 內沒有 `.venv`、`.coverage`、`.pytest_cache`。
  - 有 gitignored 的 `.mypy_cache/`、`.ruff_cache/`、`__pycache__/`，是 mypy、ruff 執行時產生的。
- **遵守事項**：
  - 沒有連外部資料源，全部用 `tmp_path` 加 MockTransport。
  - worktree 裡沒有 `backend/data/` 目錄，沒有碰任何 `.db`，沒讀 `.env*`。
  - 沒有 push、force、rebase、amend；只結束了我自己啟動的背景行程，而且都已自然結束。
  - 讀檔範圍：`market.py`、`index.py`，另外為了 G-12 讀了 `app/api/bars.py`，為了查 RC-1645 第 5 點 grep 了 `app/api/deps.py`。都在 backend 的具體子目錄內，全部唯讀。

## 下一步

1. **risk-compliance-officer**：裁定第一節 3 的 (a)(b)(c)。
   - 選項 A：接受包裝（以冷卻句為先例），把 G-12 改成 `endswith(PROVIDER_REASON_PREFIX + NEW)`。
   - 選項 B：要求這句在 API 層原樣單獨送出。這要另開任務改 `market.py` 和 `index.py`，可能還要 tech-architect 確認是否牴觸 ADR-0024 D-7 (7)(iii)。
2. **coordinator / CEO**：
   - 裁定是 A 的話，授權我套用兩個 patch 並各自 commit（commit 訊息如本次結論所列），再交 qa-reviewer 審查（含 Codex 第二意見）。
   - 裁定是 B 的話，`service.py` 的 patch 仍然可用；`load_bars` 的修改要另外派工。
3. **qa-automation**：等裁定後依新版 G-12 撰寫 API 層測試。
4. **qa-e2e**（背景資料）：
   - 畫面上應該預期看到第一節實測的那段組合全文，不是只有新句。
   - 回應裡頂層 `reason` 和 `data.reason` 是同一段字串，而且 `data.source == "none"`。
   - index 和 benchmark 區塊會出現「指數 … 來源回報：本機尚無此標的…」。
