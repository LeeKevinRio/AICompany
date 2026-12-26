# seam 登記檔裁定（ADR-0035 E-37）

- 審查者／交件者：tech-architect
- 日期：2026-12-26
- 轉存：coordinator，逐字轉存 subagent 最終回報

---

**裁定：核可登記 `cash_floor_gap_notice`，但同一 PR 要在 ADR-0035 檔尾補一條「釐清九 E-37」。**
1. **核可理由**：它是全新的最外層鍵，我用 Grep 確認 golden 內沒有同名；`deltas`、`filled` 都為空，不改既有值，也不需要風控另行確認。內層的 `lead`、`steps`、`footnotes` 不登記。「登記後 32 條全過」是 dev-lead 試跑的結果，我沒有執行測試。
2. **檔名與 owner**：`rc2287.json`／`rc2287`。測試強制檔名等於 owner；E-6 第 1 點要求各案各自建檔，所以不能併進 `n168.json` 或 `n171a.json`。
3. **source**：E-6 第 2 點對 `added_keys` 只寫「定義它的 ADR 條號」，QB-12 也寫「擁有者 ADR 所定義」。可引用風控文件的明文只在 `deltas`（E-6 第 2 點、E-7 第 1 點）。程式只檢查 `source` 非空，擋不住這點，但 qa 照字面會判 BLOCKING，所以要補 E-37，`source` 並列兩個出處。
4. **登記檔**：`/home/user/AICompany/.claude/worktrees/agent-a5a2838ac95ae4bea/apps/stock-desk/backend/tests/golden/seam/approved/rc2287.json`，全文：
```json
{
 "owner": "rc2287",
 "added_keys": [
  {
   "key": "cash_floor_gap_notice",
   "source": "風控 RC-2287 第 5 點（work/reviews/2026-12-26-畫面揭露文字與題三問句-RC2280起-風控.md）；登記依據 ADR-0035 補充四釐清九 E-37"
  }
 ],
 "filled": [],
 "deltas": []
}
```
5. **ADR 追加文字**：加在 worktree 內 `docs/adr/0035-stock-desk-排程台同一預定執行日重複評估的決策冪等.md` 檔尾，上方一字不改（比照釐清八）：
> ## 追加（2026-12-26）：補充四釐清九
> - **E-37**（tech-architect；補 E-6 第 2 點、E-12 QB-12）：`added_keys` 的 `source` 除 ADR 條號外，也可引用風控書面裁示的條號加檔案路徑。條件：(a) 裁示明文要求以獨立欄位送出；(b) 欄位只承載揭露字面，不含計算結果或狀態；(c) 經 tech-architect 書面核可。其他新鍵仍須先有 ADR 條文。首例：`cash_floor_gap_notice`（RC-2287 第 5 點），(c) 即本條。

**約束（qa 可逐條檢查）**：golden、`GOLDEN_SHA256`、`seam_helpers.py`、`test_playbook_today_seam.py`、`n168.json`、`n171a.json` 都零 diff；PR 說明列出這個新鍵與 E-37；登記後重跑該測試檔全綠。
**交接**：tech-writer 或 dev-lead 落檔登記檔與 E-37，再交 qa-reviewer。不需要 CEO 裁示（E-7 第 5 點）。
