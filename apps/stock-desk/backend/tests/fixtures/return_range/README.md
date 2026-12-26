# return_range fixtures：來源與產生方式

與上層目錄的合成 fixture 不同，這兩個檔**是真實資料**，用來鎖定
`app/return_range/methods.py` 與研究腳本的計算等價。請勿手改；sha256 釘在
`tests/test_return_range_golden.py`。

| 檔案 | 內容 | 來源（相對於 repo 根目錄） |
| --- | --- | --- |
| `taiex_close_20170703_20261215.csv` | 加權指數（價格指數，不含息）每日收盤，2,306 列 | `work/research/2026-12-16-預測準確度盤點/data/raw/taiex/taiex/*.json`（證交所官方月檔） |
| `golden_h5_80_taiex.csv` | 研究的逐日 5 日 80% 區間，`symbol == TAIEX` 的 1,987 列，逐行原樣複製 | `work/research/2026-12-26-區間預測/out/daily_h5_80.csv` |

- 研究計算：`work/research/2026-12-26-區間預測/range_lib.py`，
  sha256 `13020f98a13f6a1a6acd2f8b31d3b7cea4d994ba1a6fec42216529d54155ee52`。
- 取數範圍與 `run_range_eval.py` 的 `load()` 相同：最長連續區段，截至 2026-12-15。
- golden 檔的報酬與上下緣單位為百分比（對數報酬乘 100），四捨五入到三位小數；
  `hit_*` 是研究以未四捨五入的數值判定。

## 產生指令

在 `apps/stock-desk/backend` 執行，不連網：

```bash
uv run --frozen python - <<'PY'
from pathlib import Path

import pandas as pd

from scripts.replay_eval import twse_raw as tw

root = Path.cwd().parents[2]
out = Path("tests/fixtures/return_range")

tx, _ = tw.load_taiex(root / "work/research/2026-12-16-預測準確度盤點/data/raw")
tx = tw.restrict(tw.longest_contiguous(tx), None, pd.Timestamp("2026-12-15"))
rows = [f"{d:%Y-%m-%d},{c!r}\n" for d, c in zip(tx["date"], tx["close"].tolist())]
(out / "taiex_close_20170703_20261215.csv").write_bytes(("date,close\n" + "".join(rows)).encode())

src = root / "work/research/2026-12-26-區間預測/out/daily_h5_80.csv"
lines = src.read_bytes().splitlines(keepends=True)
kept = [lines[0], *(x for x in lines[1:] if x.rstrip().endswith(b",TAIEX"))]
(out / "golden_h5_80_taiex.csv").write_bytes(b"".join(kept))
PY
```
