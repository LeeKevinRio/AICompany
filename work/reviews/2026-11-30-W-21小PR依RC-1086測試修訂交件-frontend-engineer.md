# W-21 小 PR 依 RC-1086 測試修訂交件（1f9baa0b）

- 審查者：frontend-engineer
- 日期：2026-11-30
- 轉存：coordinator，逐字轉存 subagent 最終回報

---

## 本次結論
RC-1086 的測試修訂已完成，只改測試檔，新 commit 是 `1f9baa0b`，沒有 push。程式檔零差異，C-1 不變。

## 各部門回報

### frontend-engineer
這個 commit 只改 `apps/stock-desk/frontend/app/position/[symbol]/__tests__/adviceXrefInsufficientW21.test.ts`，22 行新增、5 行刪除。

- RC-1082 第 3 條改成新文，原本的單一測試拆成兩個：
  - 路徑 B 持有卡：「命中規則方向」區塊存在，至少一列含「（命中動作：」，而且至少印出一個標籤（防空轉）。
  - 路徑 B 候選卡：只斷言區塊存在，不斷言前綴，也不斷言至少印出一個標籤。
- 第 1 條（標籤只能在含前綴的 `<li>` 內）在候選卡上照舊。
  - 候選卡沒有標籤時，這條自然成立。
  - 第 2 條（路徑 A、C）沒有動。
- qa 的 low 項處理：
  - C-2 的 `<= 3` 改成 `toBe(3)`，測試標題一併修正。
  - 「RC-1050 第 1 項的 `toBe` 斷言放在新測試檔，不是 `componentWordingScan.test.ts`」這句，請寫進 PR 說明。`componentWordingScan.test.ts` 只加了禁用詞掃描的清單項。
- 模擬 L-8 驗證：
  - 我暫時把 `AdviceCardView.tsx` 的方向列括號整段拿掉（同時移除沒用到的 import），再跑所有名稱含「candidate」的測試，67 個全部通過。
  - 驗證完我用事先備份把檔案還原，`git status` 只剩測試檔那一項，沒有 commit 任何非測試檔的改動。
  - 持有卡的路徑 B 測試在這個模擬裡我沒有跑，因為它們本來就該要求括號存在。

## 驗證
- `npx tsc --noEmit`：通過。
- `npx vitest run`：127 個檔、3577 個測試全部通過。測試數比上次多 1 個，因為路徑 B 的測試拆成兩個。
- `npm run build`：成功。

## 下一步
- coordinator：把 PR 說明裡 RC-1082 第 3 條，改成 RC-1086 的逐字新文，並補上 `toBe` 斷言放在新測試檔的註記。
- L-8 小 PR 合併時，候選卡不需要再改 W-21 的測試。
