# (e) 重現紀錄：官方除權息 CSV（RC-2212 條件 2）

- **執行者**：qa-automation（未參與 `official_factors.csv` 的產出；產出者是 data-engineer）
- **日期（UTC）**：2026-12-25（重跑完成後記錄的時間 2026-12-25T01:46:35Z）
- **分支 / HEAD**：`product/stock-desk` / `3a4733d46a65fbd065164b63c9647f5af5c5bffc`
- **Python**：3.11.18
- **依據**：`work/reviews/2026-12-21-RC2201樣本與Codex缺席-RC2210起-風控.md` 的 RC-2212 條件 2

## 結論

**一致。** 用紀錄所載版本的解析程式（sha256 相同），對紀錄所列的 11 個原始檔重跑，產生的 CSV 與 `events_csv.sha256` 相同，與 repo 內 `official_factors.csv` 逐位元組相同。

本紀錄只證明「這版解析程式對這些原始檔會產生這份 CSV」。它不判斷解析邏輯是否正確，也不證明原始檔確實來自證交所，不可以引用為「已獨立驗證官方資料」（RC-2212 條件 5）。

## 複製的檔案與 sha256

來源目錄：`work/research/2026-12-16-預測準確度盤點/data/raw/official/`

目的目錄（本次新建）：`/tmp/claude-0/-home-user-AICompany/3f76d891-50d3-55e1-b39d-925b8a90241a/scratchpad/repro-e/`

下列 sha256 是對複製後的檔案計算。

| 檔案 | sha256 | 與紀錄比對 |
|---|---|---|
| `parse_twt49u.py` | `3bac2dd67e3197b1767e31fa8a25c2a2a7a07463e9198ccee98699f2a11de3a2` | 一致 |
| `raw/req02_TWT49U_20160101-20161231.json` | `dfe901d7c04a0307af85926b9af299942303a0b94157e7ce9f6606e350e2fd49` | 一致 |
| `raw/req03_TWT49U_20170101-20171231.json` | `de70dc542b8060ee5ca233940a63c20f6be1a8cadd0708d306513d6da5fa295d` | 一致 |
| `raw/req04_TWT49U_20180101-20181231.json` | `545970ec1cbac87c38e05f1cd025e2682053c8de4bb8885ff09da4ada62a840a` | 一致 |
| `raw/req05_TWT49U_20190101-20191231.json` | `a57a38ff0c543ac32d42358005328764e9a8b422f4277f36ccb4180832fb9451` | 一致 |
| `raw/req07_TWT49U_20200101-20201231.json` | `76b7223a22fb51170896f1e73bfee1ca1725f7d1bf5f5a84f6aad421febc76d3` | 一致 |
| `raw/req08_TWT49U_20210101-20211231.json` | `48a41aa189a3e5d3cf32dfababa5ff3b0bcbe41b2de94768bd4fd7241d53409b` | 一致 |
| `raw/req09_TWT49U_20220101-20221231.json` | `86582fffdee1469f3168fcabbd1bfd629a4c423e1a64c80ac76a7aac14fdce05` | 一致 |
| `raw/req10_TWT49U_20230101-20231231.json` | `06c38f82c0e56ab115dad8eb92fadfdbfbb4b5bdf6012555a4361c0ad68221ae` | 一致 |
| `raw/req11_TWT49U_20240101-20241231.json` | `4d0856328accdf031952ba9c4e6285491a531286f999c6c9e21ef44c7e11fec7` | 一致 |
| `raw/req12_TWT49U_20250101-20251231.json` | `15d387dc94a6e85cc2edd835dc6987a830eb7a33a4fe924b8be141f0d5c72d79` | 一致 |
| `raw/req13_TWT49U_20260101-20261231.json` | `52515985a3df2c5b0d2f7ef1b182a265376228c3c927ef643deddfd3aeef1146` | 一致 |

未複製 req01、req06 的擋頁。

## 實際執行的指令

複製與雜湊（先 `set -e`）：

```bash
src=/home/user/AICompany/work/research/2026-12-16-預測準確度盤點/data/raw/official
S=/tmp/claude-0/-home-user-AICompany/3f76d891-50d3-55e1-b39d-925b8a90241a/scratchpad
d=$S/repro-e
mkdir $d && mkdir $d/raw
cp "$src/parse_twt49u.py" $d/
for n in 02 03 04 05 07 08 09 10 11 12 13; do cp $src/raw/req${n}_*.json $d/raw/; done
sha256sum $d/parse_twt49u.py $d/raw/*.json
```

重跑與比對：

```bash
O=/home/user/AICompany/work/research/2026-12-16-預測準確度盤點/data/raw/official
cd /tmp/claude-0/-home-user-AICompany/3f76d891-50d3-55e1-b39d-925b8a90241a/scratchpad/repro-e || exit 1
python3 -I parse_twt49u.py --raw-dir raw --out repro_official_factors.csv; echo "exit=$?"
sha256sum repro_official_factors.csv "$O/official_factors.csv" "$O/official_provenance.yaml"
cmp repro_official_factors.csv "$O/official_factors.csv"; echo "cmp_exit=$?"
wc -l repro_official_factors.csv "$O/official_factors.csv"
python3 -I - "$O/official_provenance.yaml" <<'E'
import hashlib, re, sys
t = open(sys.argv[1], encoding="utf-8").read()
rec = dict(re.findall(r'- path: "(raw/[^"]+)"\n\s+sha256: "([0-9a-f]{64})"', t))
have = {"raw/" + p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in __import__("pathlib").Path("raw").glob("*.json")}
print(len(rec), len(have), rec == have)
E
date -u +%Y-%m-%dT%H:%M:%SZ
cmp parse_twt49u.py "$O/parse_twt49u.py"; echo $?
```

## 執行輸出

```
file req02_TWT49U_20160101-20161231.json: window 2016-01-01..2016-12-31
file req03_TWT49U_20170101-20171231.json: window 2017-01-01..2017-12-31
file req04_TWT49U_20180101-20181231.json: window 2018-01-01..2018-12-31
file req05_TWT49U_20190101-20191231.json: window 2019-01-01..2019-12-31
file req07_TWT49U_20200101-20201231.json: window 2020-01-01..2020-12-31
file req08_TWT49U_20210101-20211231.json: window 2021-01-01..2021-12-31
file req09_TWT49U_20220101-20221231.json: window 2022-01-01..2022-12-31
file req10_TWT49U_20230101-20231231.json: window 2023-01-01..2023-12-31
file req11_TWT49U_20240101-20241231.json: window 2024-01-01..2024-12-31
file req12_TWT49U_20250101-20251231.json: window 2025-01-01..2025-12-31
file req13_TWT49U_20260101-20261231.json: window 2026-01-01..2026-12-31
0050: 21 events, kinds=['息']
2330: 34 events, kinds=['息']
exit=0
cmp_exit=0
11 11 True
```

`11 11 True` 表示紀錄的 `raw_files` 有 11 筆、複製的 `.json` 有 11 個，檔名與 sha256 的對應完全相同。解析程式的 `cmp` 結束碼為 0。

## 比對結果

| 項目 | 值 | 結果 |
|---|---|---|
| 重跑 CSV sha256 | `18dedf8670e89999cbe315997fc28178a3c89f0947e5810faaf1fbad4bf17115` | |
| 紀錄檔 `events_csv.sha256` | `18dedf8670e89999cbe315997fc28178a3c89f0947e5810faaf1fbad4bf17115` | 一致 |
| `cmp` 重跑 CSV 與 `official_factors.csv` | 結束碼 0，兩檔各 56 行 | 一致 |

## 紀錄檔狀態備註

- 本次比對時，`official_provenance.yaml` 的 sha256 是 `fcd74c3d794ce6b1d742f17fd2a57bc5de45f97fa510ddba774c4db24b431a9f`。
- 該檔在工作區有未 commit 的修改，不是本次執行者所改。`git diff` 顯示只改了一行檔頭註解與 `review` 區塊（回填 (e) 審查紀錄）；`raw_files`、`events_csv`、`parser` 三段與 HEAD 版本相同。
- `review` 區塊的內容不在本次重現範圍，未查核。
