# 日線不符頻率統計作業說明修訂（N1～N7）

- 審查者：data-engineer
- 日期：2026-12-09
- 轉存：coordinator，逐字轉存 subagent 最終回報

---

## 本次結論
N1～N7 加口徑提醒，都已修進 `/home/user/AICompany/work/dispatch/2026-12-09-日線不符頻率統計作業說明.md`。未 commit，未連真實資料庫，未讀 `apps/stock-desk/backend/data/`，未讀 `.env*`。

改動摘要：
- **N1**：備份改成 `sqlite3 -readonly "$SRC" ".backup '$DEST'"`。「對來源只讀」那句照 qa 重寫：不改來源資料，也不擋後端寫入；備份期間持有讀交易，大庫加頻繁寫入時可能重跑、WAL 暫時變大，不會損壞來源。
- **N2**：Python 備選改用 `pathlib.Path(...).resolve().as_uri()`。
- **N3、N4**：
  - 先 `WORK="$(mktemp -d)"`，備份副本與統計腳本都放進 `$WORK`，不再用固定的 `/tmp` 檔名。
  - 清理改為 `rm -rf "$WORK"`，並註明含 `-wal`、`-shm`。
- **N5**：限制第 3 點改成直白寫法，明說負 volume 或非整數 volume 仍會被算進 V-4 與「被判不符」，主表是上界。腳本新增排除後的輸出，詳見下一節。回報格式也要求附上這組數字。
- **N6**：V-5 改寫成「快取路徑上實質為 0」，並說明原因（`fromisoformat` 讀、`isoformat()` 輸出，無法解析的列被跳過）。`stored_dates_not_YYYY-MM-DD` 註明為不受窗口限制的診斷數字，不是 V-5 的來源。
- **N7**：改成 `DATE_RE = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}")` 加 `DATE_RE.fullmatch(...)`。
- **口徑提醒**：限制第 4 點補了一句。窗口內同時有 demo 列和真實列時，使用者看到的那一批含 demo 列，但「全部來源合計」排除了 demo 列的違反。

## N5 新增腳本邏輯（請 qa 快速複審這段）
- **判斷邏輯沒有動**：V-3、V-4、V-5 的條件和原本相同。差別只在每一列的違反結果先收進暫存的 `row_flags`，不再直接寫入 `flags`。
- **提前計算 `corrupt`**：移到每列處理的最前面。條件是 volume 的 `typeof` 不是 integer 或 volume < 0、`date.fromisoformat` 失敗、四個價格任一個 `Decimal()` 失敗，也就是 `cache.get` / `PriceBar` 會跳過的列。
- **兩份違反記錄**：
  - `flags[key] |= row_flags`，不論 `corrupt` 與否。主表照舊，是上界。
  - `flags_visible[key] |= row_flags`，只在 `not corrupt` 時寫入。
- **`summarize` 與 `line` 新參數**：`summarize` 和 `line` 多了 `flag_map` 參數，`line` 的預設值是 `flags`，所以原本的輸出完全不變。
- **新增三類輸出列**：各真實來源各一列，加 `ALL_REAL_SOURCES` 一列，標示 `[EXCLUDING rows cache.get skips]`，用 `flags_visible` 計算。分母仍用 `seen`，所以兩組數字分母相同、只有違反數不同。
- **已知殘留**：
  - 腳本沒有檢查 `as_of` 能否解析，所以排除後的數字仍可能略高。文件已寫明。
  - V-5 的遞增比較（`prev_date`）仍以所有列計算，沒有只用可見列。快取主鍵與排序讓此影響實質為 0。

## 驗證
- 用 scratchpad 的假 SQLite 重新煙霧測試（四列：兩個來源、一列 `demo_synthetic`、一列負 volume，不是真實資料）。文件內腳本抽出後實跑，輸出符合預期：
  - 主表：來源 b 為 `unusable=1`（V-4=1），合計 `unusable=2`。
  - 排除後：來源 b 變成 `unusable=0`，合計 `unusable=1`，也就是負 volume 的那檔被排除。
  - `demo_synthetic` 單獨一列，沒有納入合計。
  - `rows_cache_get_would_skip_in_window` 為 1 列、1 檔。
- 假資料庫與抽出的腳本在 scratchpad：`/tmp/claude-0/-home-user-AICompany/3f76d891-50d3-55e1-b39d-925b8a90241a/scratchpad/`，不在 repo 內。
- 沒有重跑 `-readonly` 備份和 `mktemp` 的 bash 指令，也沒有跑 `sqlite3` CLI，因為不碰真實資料庫；那幾行只靠閱讀確認。

## 下一步
1. qa-reviewer 快速複審上面 N5 那一段。
2. 之後交 CEO 指定執行者；執行前仍需確認資料庫路徑。
