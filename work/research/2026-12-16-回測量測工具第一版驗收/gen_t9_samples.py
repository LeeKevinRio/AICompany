"""Build T9 samples v3 and a change list against v2 (titles are the stable key)."""
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path.cwd()))
from tests import test_replay_eval_summary as t  # noqa: E402
from scripts.replay_eval import report  # noqa: E402
from scripts.replay_eval.report import render_summary  # noqa: E402

U = t.INTERVALS["undetermined"]
M = {"phase": None}
R = t.reason_intervals
BLOCKED = "【注意】此樣本的字面含「不一定會」，命中禁用字串「一定會」（定稿二 (B)）；工具目前會擋下、不產出 summary.md，待風控裁示。以下為關閉禁用詞檢查後的渲染結果，僅供核對。"


def direct(si):
    return render_summary(si), None


def dec(*a, blocked=False, **k):
    if blocked:
        return t.via_decide(*a, enforce_banned=False, **k), BLOCKED
    return t.via_decide(*a, **k), None


f, LONG, SHORT = t._f, t.LONG, t.SHORT
G1, G2, G3 = t.G1, t.G2, t.G3
sec1 = [
    ("RC-2090 方向相反、暫不提供類別與數字", direct(t._inputs(category=None, withheld="direction_reversed: check code before any category"))),
    ("RC-2090 待核定句（未知閘門代號 ZZ9）", direct(t._inputs(failed_gates=["Q1", "ZZ9"]))),
    ("RC-2082 多標的終點：急跌、急漲、未觸發混合（實務上無差異）", direct(t._inputs(symbols=t.multi(), **M))),
    ("RC-2082 多標的終點：全部未觸發（實務上無差異）", direct(t._inputs(symbols=t.multi(endpoints="none"), **M))),
    ("RC-2083 多標的對照數字，其中 2330 高低不確定", direct(t._inputs(symbols=t.multi(uncertain="2330"), **M))),
    ("RC-2084 多標的改後報酬較高", direct(t._inputs(category="improve", p1=t.INTERVALS["improve"], symbols=t.multi(), **M))),
    ("RC-2084 多標的改後報酬較低", direct(t._inputs(category="worse", p1=t.INTERVALS["worse"], symbols=t.multi(), **M))),
    ("RC-2084 多標的跟卡進出完全相同（3 檔加總）", direct(t._inputs(category="identical_positions", symbols=t.multi(same=True), **M))),
    ("RC-2085 未達卡片期間門檻揭露（含沒有卡片的標的）", direct(t._inputs(symbols=t.multi()[:2], excluded=[t.fig("2882", "2025-03-03", "2026-12-15"), t.fig("00878", None, None)], **M))),
    ("RC-2086 完整版｜單標的（實務上無差異）", direct(t._inputs())),
    ("RC-2086 完整版｜多標的（無法判定，理由一）", direct(t._inputs(category="undetermined", reasons=[t.R1], p1=R([t.R1]), symbols=t.multi(), **M))),
    ("RC-2086 簡短版｜單標的（理由四、一、二）", direct(t._inputs(category="undetermined", reasons=[t.R1, t.R2, t.SPARSE], episodes={"lag1": 8, "lag2": 8}, p1=U))),
    ("RC-2086 簡短版｜多標的（理由四，3 檔加總）", direct(t._inputs(category="undetermined", reasons=[t.SPARSE], episodes={"lag1": 9, "lag2": 7}, p1=R([t.SPARSE]), symbols=t.multi(), **M))),
    ("RC-2087 理由五（單獨成立）", direct(t._inputs(category="undetermined", reasons=[t.R5], guard_symbols=["2882"], p1=t.INTERVALS["worse"], symbols=t.multi(), **M))),
    ("RC-2087 理由三（單獨成立）", direct(t._inputs(category="undetermined", reasons=[t.R3], guard_symbols=["2330"], p1=t.INTERVALS["improve"], symbols=t.multi(), **M))),
    ("RC-2088 沒有任何標的達門檻（含沒有卡片的標的）｜暫定", direct(t._inputs(category=None, withheld=t.NO_SYMBOL, symbols=[], excluded=[t.fig("0050", "2025-03-03", "2026-12-15"), t.fig("2330", None, None)], **M))),
    ("RC-2088 沒有任何標的達門檻｜正式", direct(t._inputs(category=None, withheld=t.NO_SYMBOL, symbols=[], excluded=[t.fig("0050", "2025-03-03", "2026-12-15")], **t._formal()))),
    ("RC-2070 理由四｜單標的（併理由一、二）", direct(t._inputs(category="undetermined", reasons=[t.R1, t.R2, t.SPARSE], episodes={"lag1": 8, "lag2": 8}, p1=U))),
    ("RC-2071 跟卡進出完全相同｜單標的、暫定", direct(t._inputs(category="identical_positions", symbols=[t.fig(same=True, days_differ=12)]))),
    ("RC-2072 閘門 V4 失敗", direct(t._inputs(failed_gates=["V4"]))),
    ("RC-2072 閘門 V7 失敗", direct(t._inputs(failed_gates=["V7"]))),
    ("RC-2072 閘門 V8 失敗", direct(t._inputs(failed_gates=["V8"]))),
    ("RC-2072 閘門 V8、V7、V4、V2 同時失敗", direct(t._inputs(failed_gates=["V8", "V7", "V4", "V2"]))),
    ("RC-2072 閘門 V7、Q1、V8、V6 同時失敗｜正式", direct(t._inputs(failed_gates=["V7", "Q1", "V8", "V6"], **t._formal()))),
]
syms3 = lambda **k: [f("0050", **k), f("2330", **k)]
sec2 = [
    ("RC-2102 理由三（和理由四並存）", direct(t._inputs(category="undetermined", reasons=[t.R3, t.SPARSE], guard_symbols=["2330"], episodes={"lag1": 8, "lag2": 9}, p1=t.INTERVALS["improve"], symbols=t.multi(), **M))),
    ("RC-2102 理由五（和理由四並存）", direct(t._inputs(category="undetermined", reasons=[t.R5, t.SPARSE], guard_symbols=["2882"], episodes={"lag1": 8, "lag2": 9}, p1=t.INTERVALS["worse"], symbols=t.multi(), **M))),
    ("RC-2106 閘門 RC130 單獨失敗", direct(t._inputs(failed_gates=["RC130"]))),
    ("RC-2106 閘門 RC130 和 V2 同時失敗", direct(t._inputs(failed_gates=["RC130", "V2"]))),
    ("RC-2123（取代 RC-2108）樣本不足｜單標的", dec([f("0050")], insufficient=True, phase=0)),
    ("RC-2123（取代 RC-2108）樣本不足｜多標的", dec(syms3() + [f("2882")], insufficient=True, official=True, phase=1)),
    ("RC-2123（取代 RC-2108）樣本不足｜含被排除的標的（G1）", dec(syms3(), [(f("2882", SHORT), G1)], insufficient=True, phase=None)),
    ("RC-2123 樣本不足｜有方向相反附加句", dec(syms3(), insufficient=True, reversed_=True, checked=True, phase=None)),
    ("RC-2123 樣本不足｜有 G3", dec(syms3(), [(f("2882"), G3)], insufficient=True, official=True, phase=1, blocked=True)),
    ("RC-2123 樣本不足｜方向相反附加句與 G3 都有", dec(syms3(), [(f("2882"), G3)], insufficient=True, reversed_=True, checked=True, official=True, phase=1, blocked=True)),
    ("RC-2120 開頭子句｜只有 G3，單標的合格", dec([f("0050")], [(f("2882"), G3)], official=True, phase=1)),
    ("RC-2120 開頭子句｜只有 G3，多標的合格", dec(syms3(), [(f("2882"), G3)], official=True, phase=1)),
    ("RC-2120 開頭子句｜G1＋G3", dec(syms3(), [(f("2882", SHORT), G1), (f("2412"), G3)], official=True, phase=1)),
    ("RC-2120 開頭子句｜G2 單獨", dec(syms3(), [(f("2882", SHORT), G2)], official=True, phase=1)),
    ("RC-2120 開頭子句｜G1＋G2＋G3（G2 含沒有卡片的標的）", dec(syms3(), [(f("2882", SHORT), G1), (f("00878", (None, None)), G2), (f("1101", SHORT), G2), (f("2412"), G3)], official=True, phase=1)),
    ("RC-2121 全部排除｜只有 G3｜暫定（Phase 0）", dec([], [(f("0050"), G3)], official=True, phase=0, blocked=True)),
    ("RC-2121 全部排除｜只有 G3｜正式", dec([], [(f("0050"), G3), (f("2330"), G3)], official=True, phase=1, blocked=True)),
    ("RC-2121 全部排除｜G1＋G3｜正式", dec([], [(f("2330", SHORT), G1), (f("2882"), G3)], official=True, phase=1, blocked=True)),
    ("RC-2121 全部排除｜G2＋G3｜正式", dec([], [(f("2330", SHORT), G2), (f("2882"), G3)], official=True, phase=1, blocked=True)),
    ("RC-2140（取代 RC-2122）適用範圍句和一般類別並存（實務上無差異）", dec(syms3(), [(f("2882"), G3)], official=True, phase=1)),
    ("RC-2140（取代 RC-2122）適用範圍句和跟卡進出完全相同、方向相反附加句並存", dec([f("0050", same=True, days_differ=40), f("2330", same=True, days_differ=40)], [(f("2882"), G3)], delta_zero=True, reversed_=True, checked=True, official=True, phase=1)),
    ("RC-2124 跟卡進出完全相同＋方向相反附加句｜單標的", dec([f("0050", same=True, days_differ=40)], delta_zero=True, reversed_=True, checked=True, phase=0)),
    ("RC-2124 跟卡進出完全相同＋方向相反附加句｜多標的", dec([f("0050", same=True, days_differ=40), f("2330", same=True, days_differ=40)], delta_zero=True, reversed_=True, checked=True, phase=None)),
]
out = ["# replay_eval summary.md 渲染樣本（T9 第三版，供風控逐字核對）", "",
       "> **合成輸入，非真實結果。** 本檔所有數字（區間、報酬、天數、段數、標的與期間）都是測試用的合成輸入，只用來檢查範本字面與分支組合，不代表任何試驗結果。",
       f"> 範本：`apps/stock-desk/backend/scripts/replay_eval/templates/dividend_trial_summary.txt`，sha256 `{report.template_sha256()}`（含 RC-2106、RC-2110、RC-2120～RC-2123）。",
       "> 第二節全部經過 `compare.decide` 產生（VerdictInputs → decide → result.json 形狀的文件 → summary_inputs → 渲染），不直接構造摘要輸入（RC-2124、RC-2129）。",
       "> 不可能出現的組合（含第二版第 14、15、405～414 份的理由三／五矛盾）已移除，改由 `tests/test_replay_eval_summary.py` 的「預期中止」測試涵蓋。",
       "> 標示【注意】的樣本：字面含「不一定會」，命中禁用字串「一定會」，工具目前會擋下，待風控裁示。", ""]
items = []
out += ["## 一、第二版指定分支（重新渲染）", ""]
for name, (text, note) in sec1:
    items.append((name, text)); n = len(items)
    out += [f"### {n}. {name}", "", text, ""]
out += ["## 二、第五輪新增（RC-2102、RC-2106、RC-2123、RC-2120～RC-2124，經過 decide）", ""]
for name, (text, note) in sec2:
    items.append((name, text)); n = len(items)
    out += [f"### {n}. {name}", ""] + ([note, ""] if note else []) + [text, ""]
out += ["## 三、T9 全分支（只含一致的輸入；重複者省略）", ""]
seen = set()
for name, si in t.BRANCHES:
    text = render_summary(si)
    if text in seen:
        continue
    seen.add(text)
    items.append((name, text)); n = len(items)
    out += [f"### {n}. {name}", "", text, ""]
Path(sys.argv[1]).write_text("\n".join(out), encoding="utf-8")

# change list vs v2 (by title)
v2 = Path(sys.argv[2]).read_text(encoding="utf-8")
blocks = re.split(r"^### (\d+)\. (.*)$", v2, flags=re.M)
old = {}
for i in range(1, len(blocks), 3):
    body = blocks[i + 2].strip("\n").rstrip()
    body = re.sub(r"\n\n## .*$", "", body, flags=re.S).strip()
    old[blocks[i + 1].strip()] = (int(blocks[i]), body)
new_n, changed, same, renum = [], [], [], 0
for k, (name, text) in enumerate(items, 1):
    if name in old:
        if old[name][1] == text.strip():
            same.append(k)
        else:
            changed.append((k, old[name][0]))
    else:
        new_n.append(k)
removed = sorted(v for name, (v, _b) in old.items() if name not in {n for n, _ in items})
print("total", len(items))
print("changed (v3 <- v2):", changed)
print("new:", new_n)
print("unchanged count:", len(same))
print("v2 removed:", removed)
