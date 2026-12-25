# 來源紀錄 review 區塊回填

- 審查者：data-engineer
- 日期：2026-12-25
- 轉存：coordinator，逐字轉存 subagent 最終回報

---

`official_provenance.yaml` 的 `review` 區塊已回填。工具本身的 (e) 核對通過，(a) 核對在 0050、2330 上通過。未 commit、未 push，`git status` 只有這一個檔被修改。

**檔案**
`/home/user/AICompany/work/research/2026-12-16-預測準確度盤點/data/raw/official/official_provenance.yaml`
- 新的 sha256：`fcd74c3d794ce6b1d742f17fd2a57bc5de45f97fa510ddba774c4db24b431a9f`
- 檔頭的「待回填」註記改為：`# review 區塊已於 2026-12-25 由 data-engineer 依 qa 的 (e) 審查紀錄回填。`
- `raw_files`、`events_csv`、`parser` 區塊未動；審查紀錄檔未動，sha256 實測仍為 `e2b5e04c…cff49`。

**review 區塊全文**
```yaml
review:
  path: "../../../../../reviews/2026-12-25-官方除權息解析程式e審查紀錄-qa.md"
  sha256: "e2b5e04cb5aaaddf6a1e048bddca7f70c7853999d326473d5df4ed729efcff49"
  parser_sha256: "3bac2dd67e3197b1767e31fa8a25c2a2a7a07463e9198ccee98699f2a11de3a2"
  conclusion: "PASS"
```

**核對方式**
函式為 `load_provenance`、`check_e(prov, events_csv)`、`check_a(prov, symbols)`。我用 `uv run --offline python -` 從 stdin 呼叫，環境變數照你指定的設定。`check_a` 傳入 `["0050","2330"]`。

**(e) 輸出（原樣）**
```
source_sha256: fcd74c3d794ce6b1d742f17fd2a57bc5de45f97fa510ddba774c4db24b431a9f
--- check_e
{'rule': 'RC-2128 (e): the official-events parser is the version qa reviewed and passed, and the events CSV is the recorded one', 'parser': {'path': 'parse_twt49u.py', 'resolved_path': '/home/user/AICompany/work/research/2026-12-16-預測準確度盤點/data/raw/official/parse_twt49u.py', 'recorded_sha256': '3bac2dd67e3197b1767e31fa8a25c2a2a7a07463e9198ccee98699f2a11de3a2', 'reviewed_sha256': '3bac2dd67e3197b1767e31fa8a25c2a2a7a07463e9198ccee98699f2a11de3a2', 'actual_sha256': '3bac2dd67e3197b1767e31fa8a25c2a2a7a07463e9198ccee98699f2a11de3a2'}, 'review': {'path': '../../../../../reviews/2026-12-25-官方除權息解析程式e審查紀錄-qa.md', 'resolved_path': '/home/user/AICompany/work/research/2026-12-16-預測準確度盤點/data/raw/official/../../../../../reviews/2026-12-25-官方除權息解析程式e審查紀錄-qa.md', 'recorded_sha256': 'e2b5e04cb5aaaddf6a1e048bddca7f70c7853999d326473d5df4ed729efcff49', 'actual_sha256': 'e2b5e04cb5aaaddf6a1e048bddca7f70c7853999d326473d5df4ed729efcff49', 'recorded_conclusion': 'PASS', 'verdict_in_file': 'PASS', 'names_parser_sha256': True}, 'events_csv': {'recorded_path': 'official_factors.csv', 'used_path': '/home/user/AICompany/work/research/2026-12-16-預測準確度盤點/data/raw/official/official_factors.csv', 'recorded_sha256': '18dedf8670e89999cbe315997fc28178a3c89f0947e5810faaf1fbad4bf17115', 'actual_sha256': '18dedf8670e89999cbe315997fc28178a3c89f0947e5810faaf1fbad4bf17115'}, 'problems': [], 'passed': True}
```

**(a) 輸出（原樣）**
```
--- check_a symbols
{'0050': {'raw_files': ['raw/req02_TWT49U_20160101-20161231.json', 'raw/req03_TWT49U_20170101-20171231.json', 'raw/req04_TWT49U_20180101-20181231.json', 'raw/req05_TWT49U_20190101-20191231.json', 'raw/req07_TWT49U_20200101-20201231.json', 'raw/req08_TWT49U_20210101-20211231.json', 'raw/req09_TWT49U_20220101-20221231.json', 'raw/req10_TWT49U_20230101-20231231.json', 'raw/req11_TWT49U_20240101-20241231.json', 'raw/req12_TWT49U_20250101-20251231.json', 'raw/req13_TWT49U_20260101-20261231.json'], 'problems': [], 'passed': True}, '2330': {'raw_files': ['raw/req02_TWT49U_20160101-20161231.json', 'raw/req03_TWT49U_20170101-20171231.json', 'raw/req04_TWT49U_20180101-20181231.json', 'raw/req05_TWT49U_20190101-20191231.json', 'raw/req07_TWT49U_20200101-20201231.json', 'raw/req08_TWT49U_20210101-20211231.json', 'raw/req09_TWT49U_20220101-20221231.json', 'raw/req10_TWT49U_20230101-20231231.json', 'raw/req11_TWT49U_20240101-20241231.json', 'raw/req12_TWT49U_20250101-20251231.json', 'raw/req13_TWT49U_20260101-20261231.json'], 'problems': [], 'passed': True}}
--- check_a raw_files
raw/req02_TWT49U_20160101-20161231.json True [] 144938 dfe901d7c04a0307af85926b9af299942303a0b94157e7ce9f6606e350e2fd49
raw/req03_TWT49U_20170101-20171231.json True [] 154193 de70dc542b8060ee5ca233940a63c20f6be1a8cadd0708d306513d6da5fa295d
raw/req04_TWT49U_20180101-20181231.json True [] 162105 545970ec1cbac87c38e05f1cd025e2682053c8de4bb8885ff09da4ada62a840a
raw/req05_TWT49U_20190101-20191231.json True [] 172570 a57a38ff0c543ac32d42358005328764e9a8b422f4277f36ccb4180832fb9451
raw/req07_TWT49U_20200101-20201231.json True [] 174294 76b7223a22fb51170896f1e73bfee1ca1725f7d1bf5f5a84f6aad421febc76d3
raw/req08_TWT49U_20210101-20211231.json True [] 191532 48a41aa189a3e5d3cf32dfababa5ff3b0bcbe41b2de94768bd4fd7241d53409b
raw/req09_TWT49U_20220101-20221231.json True [] 202115 86582fffdee1469f3168fcabbd1bfd629a4c423e1a64c80ac76a7aac14fdce05
raw/req10_TWT49U_20230101-20231231.json True [] 214658 06c38f82c0e56ab115dad8eb92fadfdbfbb4b5bdf6012555a4361c0ad68221ae
raw/req11_TWT49U_20240101-20241231.json True [] 234970 4d0856328accdf031952ba9c4e6285491a531286f999c6c9e21ef44c7e11fec7
raw/req12_TWT49U_20250101-20251231.json True [] 267698 15d387dc94a6e85cc2edd835dc6987a830eb7a33a4fe924b8be141f0d5c72d79
raw/req13_TWT49U_20260101-20261231.json True [] 296173 52515985a3df2c5b0d2f7ef1b182a265376228c3c927ef643deddfd3aeef1146
```

**注意事項**
- 紀錄檔的 `raw_files` 只涵蓋 0050、2330。若正式執行的 `--symbols` 含 2882 或 TAIEX，依 README 與 `check_a`，該標的 (a) 會不成立。
- 檔頭第一行仍寫「official_provenance 草稿」，不在本次指示範圍，我沒有改。
- README 說明，通過核對只代表紀錄齊全、前後一致、記錄後未被修改，不得描述為已獨立驗證官方資料。
