# D54 補跑：買單縮到 0 股（只交事實）

- 審查者／交件者：qa-automation
- 日期：2026-12-27
- 轉存：coordinator，逐字轉存 subagent 最終回報

---

## D54 補跑：買單縮到 0 股（qa-automation，2026-12-27，只交事實）

**先更正：我上一份回報第 0.1 點的推論「`SHRINK_TO_ZERO_NOTE` 一般開頁看不到」是錯的。** Z1 實機看得到。TA 與 qa-e2e 的兩項推論和本次實機觀察相符。

`cf834914`，環境與腳本沿用 D49。固定 T=2026-12-24，不重播（沒用 firstview）。2317 與 2330 各三批，價格恆 100，無持股，TOTAL_DEPLOY 1,000,000（一批 666 股），u=102。

### 造資料與手算
B0 = C − 0.3×(C+H) − R，H=0。

| | 資料 | 第一次呼叫 | 第二次呼叫（2317 的 666 股已在帳冊，R 增加 67,932） |
|---|---|---|---|
| Z1 | 現金 97,100，無舊買單 | B0 = 97,100 − 29,130 = **67,970**。2317 得 666 股（用 67,932），剩 38；2330 得 floor(38/102) = **0** | R = 67,932，B0 = **38** > 0。2330 仍是候選，得 0 股 |
| Z2 | 現金 97,920；另有 1101 舊買單 6 股（612 元，執行日 12-23，無日線） | B0 = 97,920 − 29,376 − 612 = **67,932**。2317 得 666 股，剩 0；2330 得 **0** | R = 68,544，B0 = **0**，原因 6 成立；(97,920 − 68,544) / 97,920 = 30.0% |

Z2 的 6 股舊買單是為了讓「剛好 0」用整數成立而加的。

### 回應紀錄
每次開頁呼叫兩次（呼叫 1、2），重新整理再兩次（呼叫 3、4）。畫面留下的是呼叫 2 與呼叫 4。桌機與 375px 結果相同。四次的 `directives` 都只有 2317 666 股。`rules_fully_evaluated` 都是 `false`，`no_directive_note` 都是 `null`。

**Z1**：呼叫 1 到 4 的 `warnings` 都只有這一句：
> 鐵律①現金 30%：計入尚未入帳買單的預留後，本次可用額度依代號順序分配，輪到 2330 第 1 批時已不足買進 1 股，本批不開買單。

- 與風控 RC-2006 的 `SHRINK_TO_ZERO_NOTE` 代入後逐字一致。
- 一般開頁後、重新整理後，DOM 都有這句，各出現 1 次。
- 沒有開頭句，沒有原因 6。

**Z2**：
- 呼叫 1 的 `warnings` 只有上面那句縮到 0。
- 呼叫 2、3、4 的 `warnings` 是兩句：
  > 這次評估不會再開新買單。額度計算方面的原因如下：
  > 計入尚未入帳買單的預留 68,544 元後，帳上現金為 29,376 元，約占總資產 97,920 元的 30.0%，沒有高於鐵律①的 30%，沒有可用來買進的額度。
- 開頭句與原因 6 的字面符合風控句型。
- 一般開頁後與重新整理後，畫面顯示這兩句，沒有縮到 0 句。也就是呼叫 1 的那句在畫面上看不到。

### 版面與 log
- 桌機與 375px 沒有重疊，沒有整頁水平捲動。
- Z1 沒有日期斷行。
- Z2 有長句內日期斷行，屬上次已回報的類型（1101 未結算那幾行：桌機 2026-12-23，375px 2026-12-22）。
- console error／warning、pageerror、failed request 都是 0。

### 截圖與原始資料
根目錄 `/tmp/claude-0/s/335715294643/scratchpad/e2e-pr1/`。
- `shots/z1_shrink_zero-desktop-a.png`、`z1_shrink_zero-desktop-b-reload.png`
- `shots/z1_shrink_zero-mobile375-a.png`、`z1_shrink_zero-mobile375-b-reload.png`
- `shots/z2_exact_zero-desktop-a.png`、`z2_exact_zero-desktop-b-reload.png`
- `shots/z2_exact_zero-mobile375-a.png`、`z2_exact_zero-mobile375-b-reload.png`
- `api/<同名>.json`：`b-reload` 檔是累積的，含四次呼叫。
- `logs/results.json`；seed 在 `scripts/seed.py` 的 `z1_shrink_zero`、`z2_exact_zero`。

### 收尾
- `git status --porcelain` 為空，HEAD `cf834914`，沒有 commit。
- 我啟動的程序都已停掉；事後再查，沒有任何程序的工作目錄在該 worktree。3000 與 8000 已釋放。dev-lead 可以接手改測試檔。
