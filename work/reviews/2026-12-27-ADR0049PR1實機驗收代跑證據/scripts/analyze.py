import json, re, glob, sys
E = '/tmp/claude-0/s/335715294643/scratchpad/e2e-pr1'
R = '/home/user/AICompany/work/reviews/'
def lines(f): return open(R + f, encoding='utf-8').read().split('\n')
r2280 = lines('2026-12-26-畫面揭露文字與題三問句-RC2280起-風控.md')
r2006 = lines('2026-12-15-ADR0049修正版複核與階段一字面-RC2000起-風控.md')
r2300 = lines('2026-12-26-ADR0049改動句複核與CEO核可問句-RC2300起-風控.md')
r2448 = lines('2026-12-27-ADR0049PR1定稿更新-RC2448起-風控.md')
def quote(md, head):
    i = next(i for i, l in enumerate(md) if l.startswith(head))
    while not md[i].startswith('>'): i += 1
    out = []
    while i < len(md) and md[i].startswith('>'):
        out.append(re.sub(r'^> ?', '', md[i])); i += 1
    return [l for l in out if l]
def after(md, label, nth=0):
    hits = [i for i, l in enumerate(md) if label in l]
    i = hits[nth]
    for l in md[i:i + 8]:
        for m in re.finditer(r'`([^`]+)`', l):
            if len(m.group(1)) > 25 or ('沒有批次編號' in m.group(1) and len(m.group(1)) > 15): return m.group(1)
    raise SystemExit('not found ' + label)
b1 = quote(r2280, '### B-1′')[1:] if not quote(r2280, '### B-1′')[0].startswith('注意') else quote(r2280, '### B-1′')
b2 = quote(r2280, '### B-2 做法')
b2p = after(r2300, '**B-2′**')
notice = [b1[0].replace('{cash_floor_ratio}', '30')] + [l for l in b2 if re.match(r'\d\. ', l)] + [l for l in b2 if not re.match(r'\d\. ', l)][:-1] + [b2p.replace('{cash_floor_ratio}', '30')]
T = {
 'IRON1': after(r2006, '**IRON1（Q-1 選甲'),
 'SHRINK': after(r2006, '- **SHRINK_NOTE**'),
 'SHRINK_ZERO': after(r2006, '- **SHRINK_TO_ZERO_NOTE**'),
 'LEAD': '這次評估不會再開新買單。額度計算方面的原因如下：',
 'R1': after(r2006, '1. 帳上現金是負數'), 'R2': after(r2006, '2. T ≤ 0'),
 'R3': after(r2006, '- Q-2 選甲：`持股'), 'R4': after(r2006, '4. 限價帶不完整'),
 'R5': after(r2006, '5. 規則版本不一致'), 'R6': after(r2006, '6. 預留後不足'),
 'EST_LONG': after(r2006, '- **TOTAL_ASSETS_ESTIMATED_NOTE'),
 'EST_SHORT': after(r2300, '- **TOTAL_ASSETS_ESTIMATED_SHORT_NOTE**'),
 'UNB_NOBATCH': after(r2300, '中批次號是空值的項目'),
 'NOBATCH_ITEM': next(l for l in r2448 if l.startswith('`{symbol}（沒有批次編號）買進')).strip('`'),
}
assert after(r2300, '取代 RC-2006 同名句') if False else True
assert T['LEAD'] in '\n'.join(r2300)
def rx(t):
    parts = re.split(r'(\{[a-z_]+\})', t)
    return ''.join('(?P<%s>.+?)' % p[1:-1] if p.startswith('{') else re.escape(p) for p in parts)
OLD = ['沒有扣掉', '目前有缺口', '2026-12-11 查證', '即使沒有上面的缺口', '沒有計入總資產']
BAD = [r'None', r'第\s\s批', r'第 批']
def strings(v):
    if isinstance(v, str): yield v
    elif isinstance(v, dict):
        for x in v.values(): yield from strings(x)
    elif isinstance(v, list):
        for x in v: yield from strings(x)
res = json.load(open(E + '/logs/results.json'))
print('NOBATCH', T['NOBATCH_ITEM']); print('NOTICE', len(notice))
for key, log in res.items():
    print('\n########', key, 'steps=', log['steps'], 'console=', log['console'], 'pageErrors=', log['pageErrors'], 'failed=', log['failed'])
    for label, c in log['captures'].items():
        d = c['dom']; api = json.load(open(f'{E}/api/{key}-{label}.json'))
        todays = [a['body'] for a in api if a['url'] == '/api/playbook/today' and a['body']]
        t = todays[-1] if todays else None
        print(f'=== {label} mode={t and t["mode"]} data={t and t["data_date"]} exec={t and t["execution_date"]} ntoday={len(todays)} sameWarnLast2={len(todays)<2 or todays[-1]["warnings"]==todays[-2]["warnings"]}')
        if label.startswith('x-'):
            print('dialog texts', [p['text'] for p in d['paragraphs'] if p['tag'] == 'LI'][:8]); continue
        nt = [p['text'] for p in d['notice']['paragraphs']]
        an = t['cash_floor_gap_notice']; apin = [an['lead'], *an['steps'], *an['footnotes']]
        print(' notice count', d['notice']['count'], 'dom==api', nt == apin, 'dom==risk', nt == notice, 'details', d['notice']['insideDetails'], d['notice']['collapsibles'],
              'style', sorted({(p['fontSize'], p['color']) for p in d['notice']['paragraphs']}))
        whole = d['bodyText'] + ''.join(strings(t))
        allapi = ''.join(s for a in api for s in strings(a['body']))
        print(' old', [o for o in OLD if o in whole or o in allapi], 'bad', [b for b in BAD if re.search(b, d['bodyText']) or re.search(b, allapi)])
        domtexts = [p['text'] for p in d['paragraphs']]
        missing = [w for w in t['warnings'] if w not in domtexts and w not in d['mainText']]
        print(' warnings', len(t['warnings']), 'missingFromDOM', len(missing), missing)
        pos = []
        for i, w in enumerate(t['warnings']):
            tags = []
            for n, tpl in T.items():
                if n in ('IRON1', 'UNB_NOBATCH', 'NOBATCH_ITEM'): continue
                m = re.fullmatch(rx(tpl), w) or re.fullmatch(r'(?P<prefix>\w+)：' + rx(tpl), w)
                if m: tags.append((n, m.groupdict()))
            items = re.findall(rx(T['NOBATCH_ITEM']), w)
            unb = re.findall(r'(\w+)（沒有批次編號，預定 (\d{4}-\d\d-\d\d) 執行）', w)
            pos.append(tags[0][0] if tags else '-')
            print(f'  W{i} [{tags[0][0] if tags else "-"}] {w if label=="a" else w[:60]}')
            if tags and tags[0][1]: print('     values', tags[0][1])
            if items or unb: print('     nobatch RC2448 matches', len(items), items, 'unbounded-nobatch', unb, 'occurrences「沒有批次編號）買」', w.count('沒有批次編號）買'))
        print(' template order', pos)
        msg = [a['body']['message'] for a in api if a['url'].endswith('emergency-exit') and a['body']]
        for m_ in msg: print(' EXITMSG', m_, '\n  RC2448 matches', re.findall(rx(T['NOBATCH_ITEM']), m_), 'inDOM', m_ in d['mainText'])
        rs = [r.get('rule_summary', '') for r in (x.get('directive', {}) for x in t['directives'])]
        for x, s in zip(t['directives'], rs):
            if '鐵律①' in s: print('  rule_summary', s, 'inDOM', s in d['bodyText'])
        print(' directives', [(x['directive']['symbol'], x['directive']['batch_no'], x['directive']['action'], x['directive']['shares'], x['directive']['rule_id']) for x in t['directives']])
        print(' pend', None if not t.get('pending_exit_block') else 'yes', 'settlement', json.dumps(t.get('settlement'), ensure_ascii=False)[:1500])
        print(' dbRows', c['dbRows'])
        print(' page', d['page'], 'overlaps', d['overlaps'], 'clipped', d['clipped'])
        print(' splits', d['splits'])
        long = [(p['scrollWidth'], p['clientWidth'], p['textOverflow'], p['lineClamp'], p['text'][:20]) for p in d['paragraphs'] if p['text'] in t['warnings'] or len(p['text']) > 150]
        print(' longP (sw,cw)', len(long), 'sw>cw', [l for l in long if l[0] > l[1] + 1], 'ellipsis/clamp', [l for l in long if l[2] != 'clip' or l[3] != 'none'])
        for w_, L in c['ledger'].items():
            fl = L['fields']
            print(f'  L{w_}: rows={len(fl)} multiLine={[(f.get("row"),f["lineTexts"]) for f in fl if f.get("lineBoxes",0)>1]} dateSplit={[f["row"] for f in fl if f.get("dateSplit")]} missing={[f for f in fl if f.get("missingField") or f.get("zeroWidthChars") or not f.get("date")]} clipOverlap={[f["row"] for f in fl if f.get("outsideGrid") or f.get("overlapsSibling") or f.get("scrollWidth",0)>f.get("clientWidth",0)+1]} lines={sorted({f.get("lineBoxes") for f in fl})} page={L["page"]} overlaps={L["overlaps"]} clippedN={len(L["clipped"])}')
            print(f'     splits', L['splits'])
    # backend log
    b = open(f'{E}/logs/backend-{key}.log').read()
    bad = [l for l in b.split('\n') if re.search(r'ERROR|Traceback|CRITICAL', l) or re.search(r'" [45]\d\d', l)]
    warns = [re.sub(r'^\S+ \S+ ', '', l) for l in b.split('\n') if 'WARNING' in l]
    print(' backend ERR', bad, 'WARN', len(warns), sorted(set(warns))[:6], 'live-attempt-lines', len([l for l in b.split('\n') if 'Connection refused' in l or 'ConnectError' in l]))
