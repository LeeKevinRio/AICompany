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
head = must_replace(head, "{各標的與各自的卡片期間}{多標的時：，{n} 檔等權合併判定}", "{symbols_periods}{pooled_clause}{excluded_clause}")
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
cat_imp = must_replace(cat_imp, "在 {標的}、{期間} 上，", "{where}")
cat_imp = must_replace(cat_imp, "{|pt1|}", "{abs_pt1}")
cat_imp = must_replace(cat_imp, "{|pt2|}", "{abs_pt2}")
small = cat_imp[cat_imp.index("{幅度小時：") + len("{幅度小時："):]
small = small[: small.index("}")]
cat_imp = must_replace(cat_imp, "{幅度小時：" + small + "}", "{small_clause}")
s1neg = cat_imp[cat_imp.index("{S1 點估計 < 0 時：") + len("{S1 點估計 < 0 時："):]
s1neg = s1neg[: s1neg.index("}")]
cat_imp = must_replace(cat_imp, "{S1 點估計 < 0 時：" + s1neg + "}", "{s1_clause}")
cat_worse = inner(L(123))
cat_worse = must_replace(cat_worse, "在 {標的}、{期間} 上，", "{where}")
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
split_at = tail.index("樣本最後一天是")
tail_single_lead, tail_rest = tail[:split_at], tail[split_at:]
assert tail_single_lead.endswith("約 {nonoverlap_n} 筆。")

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

# ---- RC-2080..2091 (argv[5])
rc8 = Path(sys.argv[5]).read_text(encoding="utf-8").splitlines()
E = lambda n: rc8[n - 1]
# RC-2082 multi-symbol endpoint (line 72)
ep = inner(E(72))
assert ep.startswith("各標的的終點：")
ep_states, whole = cut(ep, "{標的}：{")
ep_item_src = "{標的}：{" + ep_states + "}（{量化讀數}）"
assert ep.count(ep_item_src) == 1
ep_lead = ep[: ep.index(ep_item_src)]
after = ep[ep.index(ep_item_src) + len(ep_item_src):]
ep_sep_src, whole = cut(after, "{")
assert ep_sep_src == "；下一標的同格式"
ep_end = after[len(whole):]
st_drop, st_rise, st_none = ep_states.split("／")
# RC-2083 multi-symbol comparison (line 84)
cmp_ = inner(E(84))
lead_end = cmp_.index("{標的} 改前：")
cmp_lead = cmp_[:lead_end]
rest = cmp_[lead_end:]
item_end = rest.index("{下一標的同格式，每檔以『。』結束}")
cmp_item = rest[:item_end]
rest = rest[item_end + len("{下一標的同格式，每檔以『。』結束}"):]
disc_end = rest.index("{任一標的符合原條件時：")
cmp_disc = rest[:disc_end]
unc, whole = cut(rest, "{任一標的符合原條件時：")
rest = rest[disc_end + len(whole):]
unc = must_replace(unc, "{符合的標的，以『、』連接}", "{symbols}")
slip_lead_end = rest.index("{標的} 改前 {x}")
slip_lead = rest[:slip_lead_end]
rest = rest[slip_lead_end:]
slip_item_end = rest.index("{；下一標的同格式}")
slip_item = rest[:slip_item_end]
cards_multi = rest[slip_item_end + len("{；下一標的同格式}"):]
for a, b in (("{標的}", "{symbol}"),):
    cmp_item = must_replace(cmp_item, a, b)
    slip_item = must_replace(slip_item, a, b)
for a, b in (
    ("改前：訊號日收盤成交 {a}／{b}，次一交易日收盤成交 {a}／{b}", "改前：訊號日收盤成交 {a_lag1_cagr}／{a_lag1_mdd}，次一交易日收盤成交 {a_lag2_cagr}／{a_lag2_mdd}"),
    ("改後：訊號日收盤成交 {a}／{b}，次一交易日收盤成交 {a}／{b}", "改後：訊號日收盤成交 {b_lag1_cagr}／{b_lag1_mdd}，次一交易日收盤成交 {b_lag2_cagr}／{b_lag2_mdd}"),
    ("一直抱著：含息 {a}／{b}，不含息 {a}／{b}", "一直抱著：含息 {bh_tr_cagr}／{bh_tr_mdd}，不含息 {bh_price_cagr}／{bh_price_mdd}"),
):
    cmp_item = must_replace(cmp_item, a, b)
slip_item = must_replace(slip_item, "改前 {x}／{y}，改後 {x}／{y}", "改前 {a_slip_lag1}／{a_slip_lag2}，改後 {b_slip_lag1}／{b_slip_lag2}")
cards_multi = must_replace(cards_multi, "{d}", "{days_differ}")
cards_multi = must_replace(cards_multi, "約 {n} 筆", "約 {nonoverlap_n} 筆")
cards_multi = must_replace(cards_multi, "{檔數}", "{n}")
assert cmp_disc == "一直抱著只是對照基準，不是建議，而且沒有扣成本。"
# RC-2084 (lines 89, 92)
l89 = E(89)
q = [x.split("」")[0] for x in l89.split("「")[1:]]
assert q[0] == "在 {標的}、{期間} 上，"
where_multi = q[1]
where_multi = must_replace(where_multi, "{標的}（卡片期間 {起}～{迄}）{、下一標的同格式}", "{symbols_periods}")
where_multi = must_replace(where_multi, "{檔數}", "{n}")
l92 = E(92)
q92 = [x.split("」")[0] for x in l92.split("「")[1:]]
pos_multi = must_replace(cat_pos, q92[0], q92[1])
pos_multi = must_replace(pos_multi, "{檔數}", "{n}")
# RC-2085 (lines 98, 100)
excl = inner(E(98))
assert excl.startswith("{有標的未達卡片期間門檻時：") and excl.endswith("}")
excl = excl[len("{有標的未達卡片期間門檻時："):-1]
excl = must_replace(excl, "{標的}（卡片期間 {起}～{迄}）{、…}", "{symbols_periods}")
l100 = E(100)
no_cards = l100[l100.index("「") + 1: l100.index("」")]
no_cards = must_replace(no_cards, "{標的}", "{symbol}")
# RC-2086 (lines 109, 111)
div_full = inner(E(109))
div_multi, whole = cut(div_full, "{多標的時：")
div_full = must_replace(div_full, whole, "{multi}")
div_short = inner(E(111))
div_multi2, whole = cut(div_short, "{多標的時：")
div_short = must_replace(div_short, whole, "{multi}")
assert div_multi == div_multi2
div_multi = must_replace(div_multi, "{檔數}", "{n}")
for a, b in (("{N1}", "{n1}"), ("{N2}", "{n2}"), ("{D1}", "{d1}"), ("{D2}", "{d2}")):
    div_full = must_replace(div_full, a, b)
for a, b in (("{D1}", "{d1}"), ("{D2}", "{d2}")):
    div_short = must_replace(div_short, a, b)
# RC-2087 (line 119)
r5 = inner(E(119))
r5 = must_replace(r5, "{標的}", "{symbols}")
# RC-2088 (lines 127, 129)
noelig = inner(E(127))
noelig = must_replace(noelig, "{暫定時：【暫定結果】}", "")
noelig = must_replace(noelig, "{標的}（卡片期間 {起}～{迄}）{、下一標的同格式}", "{symbols_periods}")
l129 = E(129)
assert l129[l129.index("「") + 1: l129.index("」")] == "{標的}（沒有卡片）"

# ---- RC-2100..2112 (argv[6])
rc10 = Path(sys.argv[6]).read_text(encoding="utf-8").splitlines()
F = lambda n: rc10[n - 1]
assert F(103).startswith("- `gate_RC130`：「")
gate_rc130 = F(103)[F(103).index("「") + 1: F(103).index("」")]
insuff = inner(F(117))
insuff = must_replace(insuff, "{暫定時：【暫定結果】}", "")
insuff = must_replace(insuff, "{標的}（卡片期間 {起}～{迄}）{、下一標的同格式}", "{symbols_periods}")
insuff = must_replace(insuff, "{有標的未達門檻時：接 RC-2085 的 excluded_clause，以「；」開頭}", "{excluded_clause}")
assert F(131).strip() == "- 完整版：" and F(133).strip() == "- 簡短版："
div_full2 = inner(F(132))
assert div_full2.count("{多標的時：（{檔數} 檔加總）}") == 2
div_full2 = div_full2.replace("{多標的時：（{檔數} 檔加總）}", "{multi}")
div_short2 = inner(F(134))
div_short2 = must_replace(div_short2, "{多標的時：（{檔數} 檔加總）}", "{multi}")
for a, b in (("{N1}", "{n1}"), ("{N2}", "{n2}"), ("{D1}", "{d1}"), ("{D2}", "{d2}")):
    div_full2 = must_replace(div_full2, a, b)
for a, b in (("{D1}", "{d1}"), ("{D2}", "{d2}")):
    div_short2 = must_replace(div_short2, a, b)
# RC-2110 replaces the RC-2086 sentences
div_full, div_short = div_full2, div_short2

# ---- RC-2120..2130 (argv[7])
rc12 = Path(sys.argv[7]).read_text(encoding="utf-8").splitlines()
G = lambda n: rc12[n - 1]
def grp(n, label):
    line = G(n)
    assert line.strip().startswith(label), (n, line)
    q = line[line.index("「") + 1: line.rindex("」")]
    return q
g1 = grp(40, "「；")
g2 = grp(42, "「；")
g3 = grp(44, "「；")
for name in ("g1", "g2", "g3"):
    pass
g1 = must_replace(g1, "{標的}（卡片期間 {起}～{迄}）{、…}", "{symbols_periods}")
g2 = must_replace(g2, "{標的}（卡片期間 {起}～{迄}）{、…}", "{symbols_periods}")
g3 = must_replace(g3, "{標的}（卡片期間 {起}～{迄}）{、…}", "{symbols_periods}")
assert g1 == excl, "RC-2120 G1 must equal the RC-2085 clause"
all_out = inner(G(51))
all_out = must_replace(all_out, "{暫定時：【暫定結果】}", "")
all_out = must_replace(all_out, "{分組列舉}", "{groups}")
g12_clause, whole = cut(all_out, "{有 G1 或 G2 標的時：")
all_out = must_replace(all_out, whole, "{g12_clause}")
list_g1 = grp(54, "- G1：「")
list_g2 = grp(55, "- G2：「")
list_g3 = grp(56, "- G3：「")
list_g1 = must_replace(list_g1, "{標的…}", "{symbols_periods}")
list_g2 = must_replace(list_g2, "{標的…}", "{symbols_periods}")
list_g3 = must_replace(list_g3, "{標的…}", "{symbols_periods}")
scope_g3_withdrawn = inner(G(62))  # RC-2122, withdrawn by RC-2140: never in the template
insuff2 = inner(G(72))
insuff2 = must_replace(insuff2, "{暫定時：【暫定結果】}", "")
insuff2 = must_replace(insuff2, "{標的}（卡片期間 {起}～{迄}）{、下一標的同格式}", "{symbols_periods}")
insuff2 = must_replace(insuff2, "{有被排除的標的時：接 RC-2120 的分組子句}", "{excluded_clause}")
insuff2 = must_replace(insuff2, "{方向相反且已查過程式時：direction_reversed_appendix 原句}", "{appendix}")
official_clause, whole = cut(insuff2, "{有 G2 或 G3 標的時：")
insuff2 = must_replace(insuff2, whole, "{official_clause}")
insuff = insuff2  # RC-2123 replaces RC-2108
# ---- RC-2140 (argv[8]) replaces RC-2122
rc14 = Path(sys.argv[8]).read_text(encoding="utf-8").splitlines()
assert rc14[30 - 1].startswith("**RC-2140")
scope_g3 = inner(rc14[34 - 1])
assert scope_g3 != scope_g3_withdrawn
# ---- RC-2153 (argv[9]): RC-2121 / RC-2123 re-worded ("不一定會" -> "可能不會")
rc15 = Path(sys.argv[9]).read_text(encoding="utf-8").splitlines()
assert rc15[70 - 1].strip() == "- **RC-2121 全文**：" and rc15[72 - 1].strip() == "- **RC-2123 全文**："
all_out_v2 = inner(rc15[71 - 1])
all_out_v2 = must_replace(all_out_v2, "{暫定時：【暫定結果】}", "")
all_out_v2 = must_replace(all_out_v2, "{分組列舉}", "{groups}")
g12_v2, whole = cut(all_out_v2, "{有 G1 或 G2 標的時：")
all_out_v2 = must_replace(all_out_v2, whole, "{g12_clause}")
assert g12_v2 == g12_clause
insuff_v2 = inner(rc15[73 - 1])
insuff_v2 = must_replace(insuff_v2, "{暫定時：【暫定結果】}", "")
insuff_v2 = must_replace(insuff_v2, "{標的}（卡片期間 {起}～{迄}）{、下一標的同格式}", "{symbols_periods}")
insuff_v2 = must_replace(insuff_v2, "{有被排除的標的時：接 RC-2120 的分組子句}", "{excluded_clause}")
insuff_v2 = must_replace(insuff_v2, "{方向相反且已查過程式時：direction_reversed_appendix 原句}", "{appendix}")
official_v2, whole = cut(insuff_v2, "{有 G2 或 G3 標的時：")
insuff_v2 = must_replace(insuff_v2, whole, "{official_clause}")
# RC-2153: only "不一定會" -> "可能不會" in exactly these two template lines
assert insuff_v2 == insuff
assert all_out_v2 == all_out.replace("不一定會", "可能不會") and all_out_v2 != all_out
assert official_v2 == official_clause.replace("不一定會", "可能不會") and official_v2 != official_clause
all_out, official_clause = all_out_v2, official_v2

sections = [
    ("provisional_mark", "【暫定結果】"),
    ("head", head),
    ("symbol_period", "{symbol}（卡片期間 {first}～{last}）"),
    ("list_separator", "、"),
    ("pooled_clause", "，{n} 檔等權合併判定"),
    ("excluded_clause", excl),
    ("excluded_clause_g2", g2),
    ("excluded_clause_g3", g3),
    ("symbol_no_cards", no_cards),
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
    ("category_identical_positions_multi", pos_multi),
    ("category_equivalent", cat_equiv),
    ("category_undetermined", cat_und),
    ("reason_separator", "；"),
    ("reason4", r4),
    ("reason4_multi", r4_multi),
    ("reason1", r1),
    ("reason2", r2),
    ("reason3", r3),
    ("reason5", r5),
    ("where_single", "在 {symbols}、{period} 上，"),
    ("where_multi", where_multi),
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
    ("gate_RC130", gate_rc130),
    ("tail_single_lead", tail_single_lead),
    ("multi_compare_lead", cmp_lead),
    ("multi_compare_item", cmp_item),
    ("multi_compare_disclaimer", cmp_disc),
    ("multi_bh_uncertain", unc),
    ("multi_slip_lead", slip_lead),
    ("multi_slip_item", slip_item),
    ("multi_item_separator", "；"),
    ("multi_cards", cards_multi),
    ("divergence_full", div_full),
    ("divergence_short", div_short),
    ("divergence_multi", div_multi),
    ("tail_rest", tail_rest),
    ("bh_uncertain", bh_unc),
    ("endpoint_triggered", trig),
    ("endpoint_sharp_drop", "急跌"),
    ("endpoint_sharp_rise", "急漲"),
    ("endpoint_reading", reading),
    ("endpoint_multi_lead", ep_lead),
    ("endpoint_multi_item", "{symbol}：{state}（{reading}）"),
    ("endpoint_multi_drop", st_drop),
    ("endpoint_multi_rise", st_rise),
    ("endpoint_multi_none", st_none),
    ("endpoint_multi_end", ep_end),
    ("endpoint_generic", generic),
    ("post_freeze_short", postf),
    ("phase0", ph0),
    ("no_eligible", noelig),
    ("insufficient_sample", insuff),
    ("insufficient_official_clause", official_clause),
    ("all_excluded", all_out),
    ("all_excluded_g12_clause", g12_clause),
    ("all_excluded_g1", list_g1),
    ("all_excluded_g2", list_g2),
    ("all_excluded_g3", list_g3),
    ("all_excluded_separator", "；"),
    ("scope_g3", scope_g3),
    ("pending", "此分支的摘要句型尚待風控核定，暫不提供摘要。"),
]
hdr = [
    "# summary.md template for the dividend-adjustment trial (target advice_card).",
    "# Fixed text is risk-compliance final text 3 (RC-2050..2060), sliced verbatim from",
    "# the risk review 回測量測工具摘要字面審-RC2050起 (2026-12-16) lines 113-128, and",
    "# RC-2070..2072 sliced from the risk review Phase0說明與分支句型-RC2070起 (2026-12-16)",
    "# lines 21, 30 and 35-37 (reason four, identical positions, V4/V7/V8 gate names), and",
    "# RC-2082..2088 sliced from the risk review T9渲染樣本核對-RC2080起 (2026-12-16)",
    "# lines 72, 84, 89, 92, 98, 100, 109, 111, 119, 127 and 129, and RC-2106, RC-2108 and",
    "# RC-2110 sliced from the risk review T9第二版核對-RC2100起 (2026-12-16) lines 103, 117,",
    "# 132 and 134 (RC-2110 replaces the RC-2086 divergence sentences), and RC-2120..2123",
    "# sliced from the risk review 官方因子排除句型-RC2120起 (2026-12-16) lines 40, 42, 44,",
    "# 51, 54-56 and 72 (RC-2123 replaces RC-2108), and RC-2140 (replacing the withdrawn",
    "# RC-2122 sentence) sliced from the risk review RC2122改字-RC2140起 (2026-12-16) line 34,",
    "# and RC-2153 (re-worded RC-2121 / RC-2123) sliced from the risk review",
    "# T9第三版核對-RC2150起 (2026-12-16) lines 71 and 73,",
    "# plus the R2-1 reading format and the R2-4 pending sentence of the spec.",
    "# {name} fields are filled by report.py. Changing any character needs a new risk",
    "# review (RC-2050 / RC-2059); tests pin this file's sha256.",
]
out = hdr[:]
for k, v in sections:
    assert "\n" not in v
    out += [f"@@ {k}", v]
text = "\n".join(out) + "\n"
assert scope_g3_withdrawn not in text, "withdrawn RC-2122 wording must not be in the template"
Path(sys.argv[3]).write_text(text, encoding="utf-8")
print("ok", len(sections))
