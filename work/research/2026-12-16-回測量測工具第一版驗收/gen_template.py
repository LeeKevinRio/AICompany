"""Build the summary template by slicing the risk final text (定稿三) verbatim."""
import sys
from pathlib import Path

src = Path(sys.argv[1]).read_text(encoding="utf-8").splitlines()
L = lambda n: src[n - 1]

def inner(line):
    a = line.index("「") + 1
    b = line.rindex("」")
    return line[a:b]

def must_replace(s, old, new):
    assert s.count(old) == 1, (old, s.count(old))
    return s.replace(old, new)

head = inner(L(113))
head = must_replace(head, "{暫定時：【暫定結果】}", "")
head = must_replace(head, "{各標的與各自的卡片期間}{多標的時：，{n} 檔等權合併判定}", "{symbols_periods}{pooled_clause}")
head = must_replace(head, "{品管尚未審查／品管已審查，{已／未}重跑程式，{n} 位審查者}", "{review_status}")
head = must_replace(head, "手續費率{已查證／尚未查證}", "手續費率{fee_status}")
head = must_replace(head, "{證交所官方資料／近似估計}{有無法還原時：，其中 {k} 次除息無法還原，當作沒有除息處理}", "{factor_source}{unrestorable_clause}")

cat_identical = inner(L(116))
cat_equiv = inner(L(117))
for a, b in (("{pt1}", "{pt1}"), ("{lo1}", "{lo1}"), ("{hi1}", "{hi1}"), ("{pt2}", "{pt2}"), ("{lo2}", "{lo2}"), ("{hi2}", "{hi2}")):
    assert a in cat_equiv
cat_und = inner(L(118))
cat_und = must_replace(cat_und, "{理由，符合幾項就列幾項，以『；』分隔}", "{reasons}")
r1 = inner(L(119)); r2 = inner(L(120)); r3 = inner(L(121))
r3 = must_replace(r3, "{標的}", "{symbols}")
cat_imp = inner(L(122))
cat_imp = must_replace(cat_imp, "{標的}、{期間}", "{symbols}、{period}")
cat_imp = must_replace(cat_imp, "{|pt1|}", "{abs_pt1}")
cat_imp = must_replace(cat_imp, "{|pt2|}", "{abs_pt2}")
small = cat_imp[cat_imp.index("{幅度小時：") + len("{幅度小時："):]
small = small[: small.index("}")]
cat_imp = must_replace(cat_imp, "{幅度小時：" + small + "}", "{small_clause}")
s1neg = cat_imp[cat_imp.index("{S1 點估計 < 0 時：") + len("{S1 點估計 < 0 時："):]
s1neg = s1neg[: s1neg.index("}")]
cat_imp = must_replace(cat_imp, "{S1 點估計 < 0 時：" + s1neg + "}", "{s1_clause}")
cat_worse = inner(L(123))
cat_worse = must_replace(cat_worse, "{標的}、{期間}", "{symbols}、{period}")
cat_worse = must_replace(cat_worse, "{|pt1|}", "{abs_pt1}")
cat_worse = must_replace(cat_worse, "{|pt2|}", "{abs_pt2}")
line124 = L(124)
rev_app = line124[line124.index("「") + 1: line124.index("」")]
rev_withheld = line124[line124.rindex("「") + 1: line124.rindex("」")]
line125 = L(125)
gate_failed = line125[line125.index("「") + 1: line125.index("」")]
gate_failed = must_replace(gate_failed, "{暫定時：【暫定結果】}", "")
gate_failed = must_replace(gate_failed, "{失敗項目}", "{failed}")
names = {}
for key, name in (("Q1", "資料品質"), ("Q2", "除權息與分割資料"), ("V1", "防止偷看未來資料"), ("V5", "與先前結果的一致性"), ("V6", "還原計算與產品的一致性")):
    assert f"「{name}」" in line125
    names[key] = name
tail = inner(L(128))
reps = [
    ("改前：訊號日收盤成交 {a}／{b}，次一交易日收盤成交 {a}／{b}", "改前：訊號日收盤成交 {a_lag1_cagr}／{a_lag1_mdd}，次一交易日收盤成交 {a_lag2_cagr}／{a_lag2_mdd}"),
    ("改後：訊號日收盤成交 {a}／{b}，次一交易日收盤成交 {a}／{b}", "改後：訊號日收盤成交 {b_lag1_cagr}／{b_lag1_mdd}，次一交易日收盤成交 {b_lag2_cagr}／{b_lag2_mdd}"),
    ("一直抱著：含息 {a}／{b}，不含息 {a}／{b}", "一直抱著：含息 {bh_tr_cagr}／{bh_tr_mdd}，不含息 {bh_price_cagr}／{bh_price_mdd}"),
    ("改前 {x}／{y}，改後 {x}／{y}", "改前 {a_slip_lag1}／{a_slip_lag2}，改後 {b_slip_lag1}／{b_slip_lag2}"),
    ("有 {d} 個交易日", "有 {days_differ} 個交易日"),
    ("約 {n} 筆", "約 {nonoverlap_n} 筆"),
    ("是 {迄}；", "是 {end}；"),
]
for a, b in reps:
    tail = must_replace(tail, a, b)
def cut(s, prefix):
    i = s.index(prefix); j = i + len(prefix); depth = 1; k = j
    while depth:
        if s[k] == "{": depth += 1
        elif s[k] == "}": depth -= 1
        k += 1
    return s[j:k - 1], s[i:k]
bh_unc, whole = cut(tail, "{兩種成交時點下，照卡片進出與含息一直抱著的高低方向不同時：")
tail = must_replace(tail, whole, "{bh_uncertain}")
trig, whole = cut(tail, "{觸發時：")
tail = must_replace(tail, whole, "{endpoint}")
generic, whole = cut(tail, "{未觸發或尚未定義時：")
tail = must_replace(tail, whole, "")
postf, whole = cut(tail, "{低於門檻或門檻未定義時：")
tail = must_replace(tail, whole, "{post_freeze}")
ph0, whole = cut(tail, "{Phase 0：")
tail = must_replace(tail, whole, "{phase0}")
trig = must_replace(trig, "{急跌／急漲}", "{state}")
trig = must_replace(trig, "{量化讀數}", "{reading}")
postf = must_replace(postf, "{N}", "{n}")
ph0 = must_replace(ph0, "{y}", "{years}")
assert "{a}" not in tail and "{b}" not in tail

# R2-1 reading format lives in the spec revision 2 (line given as argv[2])
spec = Path(sys.argv[2]).read_text(encoding="utf-8").splitlines()
rl = [l for l in spec if l.startswith("- {量化讀數} 的固定格式：")]
assert len(rl) == 1
reading = rl[0][rl[0].index("「") + 1: rl[0].index("」")]
reading = must_replace(reading, "{r60}", "{r60}")
reading = must_replace(reading, "{dd120}", "{dd120}")
pend = [l for l in spec if "此分支的摘要句型尚待風控核定，暫不提供摘要" in l]
assert pend

rc = Path(sys.argv[4]).read_text(encoding="utf-8").splitlines()
R = lambda n: rc[n - 1]
r4 = inner(R(21))
assert R(21).startswith("- 理由四（逐字）：")
r4_multi, whole = cut(r4, "{多標的時：")
r4 = must_replace(r4, whole, "{multi}")
r4 = must_replace(r4, "{N1}", "{n1}")
r4 = must_replace(r4, "{N2}", "{n2}")
assert r4_multi == "（{n} 檔加總）"
assert R(30).startswith("- 類別句（逐字）：")
cat_pos = inner(R(30))
assert "{d}" in cat_pos
def gate_name(n, key):
    line = R(n)
    assert line.startswith(f"- {key}「")
    return line[line.index("「") + 1: line.index("」")]
names["V4"] = gate_name(35, "V4")
names["V7"] = gate_name(36, "V7")
names["V8"] = gate_name(37, "V8")
assert names["V8"] == names["V1"]

sections = [
    ("provisional_mark", "【暫定結果】"),
    ("head", head),
    ("symbol_period", "{symbol}（卡片期間 {first}～{last}）"),
    ("list_separator", "、"),
    ("pooled_clause", "，{n} 檔等權合併判定"),
    ("review_not_reviewed", "品管尚未審查"),
    ("review_reviewed", "品管已審查，{rerun}重跑程式，{n} 位審查者"),
    ("rerun_yes", "已"),
    ("rerun_no", "未"),
    ("fee_verified", "已查證"),
    ("fee_unverified", "尚未查證"),
    ("factor_official", "證交所官方資料"),
    ("factor_approx", "近似估計"),
    ("unrestorable_clause", "，其中 {k} 次除息無法還原，當作沒有除息處理"),
    ("category_identical_cards", cat_identical),
    ("category_identical_positions", cat_pos),
    ("category_equivalent", cat_equiv),
    ("category_undetermined", cat_und),
    ("reason_separator", "；"),
    ("reason4", r4),
    ("reason4_multi", r4_multi),
    ("reason1", r1),
    ("reason2", r2),
    ("reason3", r3),
    ("category_improve", cat_imp),
    ("improve_small_clause", small),
    ("s1_negative_clause", s1neg),
    ("category_worse", cat_worse),
    ("direction_reversed_appendix", rev_app),
    ("direction_reversed_withheld", rev_withheld),
    ("gate_failed", gate_failed),
    ("gate_Q1", names["Q1"]),
    ("gate_Q2", names["Q2"]),
    ("gate_V1", names["V1"]),
    ("gate_V2", names["V1"]),
    ("gate_V3", names["V1"]),
    ("gate_V4", names["V4"]),
    ("gate_V5", names["V5"]),
    ("gate_V6", names["V6"]),
    ("gate_V7", names["V7"]),
    ("gate_V8", names["V8"]),
    ("tail", tail),
    ("bh_uncertain", bh_unc),
    ("endpoint_triggered", trig),
    ("endpoint_sharp_drop", "急跌"),
    ("endpoint_sharp_rise", "急漲"),
    ("endpoint_reading", reading),
    ("endpoint_reading_symbol", "{symbol}：{reading}"),
    ("endpoint_generic", generic),
    ("post_freeze_short", postf),
    ("phase0", ph0),
    ("pending", "此分支的摘要句型尚待風控核定，暫不提供摘要。"),
]
hdr = [
    "# summary.md template for the dividend-adjustment trial (target advice_card).",
    "# Fixed text is risk-compliance final text 3 (RC-2050..2060), sliced verbatim from",
    "# work/reviews/2026-12-16-回測量測工具摘要字面審-RC2050起-風控.md lines 113-128, and",
    "# RC-2070..2072 sliced from work/reviews/2026-12-16-Phase0說明與分支句型-RC2070起-風控.md",
    "# lines 21, 30 and 35-37 (reason four, identical positions, V4/V7/V8 gate names),",
    "# plus the R2-1 reading format and the R2-4 pending sentence of the spec.",
    "# {name} fields are filled by report.py. Changing any character needs a new risk",
    "# review (RC-2050 / RC-2059); tests pin this file's sha256.",
]
out = hdr[:]
for k, v in sections:
    assert "\n" not in v
    out += [f"@@ {k}", v]
Path(sys.argv[3]).write_text("\n".join(out) + "\n", encoding="utf-8")
print("ok", len(sections))
