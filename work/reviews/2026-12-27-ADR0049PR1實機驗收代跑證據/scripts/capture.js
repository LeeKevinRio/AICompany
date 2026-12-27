// e2e-fallback runner for ADR-0049 PR-1: evidence only, no verdicts.
const fs = require('fs');
const { spawn, execFileSync } = require('child_process');
const PW_RESOLVED = require.resolve('playwright');
const EXEC = '/opt/pw-browsers/chromium';
const REAL_EXEC = fs.realpathSync(EXEC);
for (const [l, p] of [['playwright', PW_RESOLVED], ['chromium', REAL_EXEC]]) {
  if (!p.startsWith('/opt/')) { console.error(`ABORT untrusted ${l}: ${p}`); process.exit(1); }
}
const { chromium } = require('playwright');
const S = '/tmp/claude-0/s/335715294643/scratchpad';
const E = `${S}/e2e-pr1`;
const BACK = '/home/user/AICompany/.claude/worktrees/agent-ae070499455a2cd91/apps/stock-desk/backend';
const PY = `${S}/venv-e2e-pr1/bin/python`;
const dead = 'http://127.0.0.1:9';
const env = (db, pin) => ({
  PATH: process.env.PATH, HOME: process.env.HOME, LANG: 'C.UTF-8', PYTHONPATH: BACK, PYTHONDONTWRITEBYTECODE: '1',
  STOCK_DESK_DB_PATH: db, E2E_TODAY: pin || '',
  HTTP_PROXY: dead, HTTPS_PROXY: dead, ALL_PROXY: dead, http_proxy: dead, https_proxy: dead, all_proxy: dead,
  NO_PROXY: 'localhost,127.0.0.1', no_proxy: 'localhost,127.0.0.1',
});

const T = '2026-12-24';
const PINNED = { pin: T, last: T };
const SCENARIOS = {
  s01_normal: PINNED, s02_shrink: PINNED, s03_insufficient: PINNED, s04_negative: PINNED,
  s04b_negative_noassets: PINNED, s05_unvalued: PINNED,
  s06_ruleset: { pin: '', last: '2026-12-25', flow: 'confirm' },
  s07_nonschedule: { pin: '', last: '2026-12-25' },
  s07b_nonschedule_reasons: { pin: '', last: '2026-12-25' },
  s08_frozen: { ...PINNED, flow: 'exit' },
  s08b_frozen_reasons: { ...PINNED, flow: 'exit' },
  s09_refresh_shrink: { ...PINNED, flow: 'refresh' },
  s10a_multi_1_4_short: PINNED, s10b_multi_long_then_perline: PINNED, s10c_multi_1_3_4: PINNED,
  s10d_multi_1_2_short: PINNED, s11a_estimate_long: PINNED, s11b_estimate_short: PINNED,
  s12a_nobatch_normal: PINNED, s12bc_nobatch_exit: { ...PINNED, flow: 'exit' },
  s14_long_unbounded: PINNED, s15_pending_sell: PINNED, s16_settlement: { ...PINNED, flow: 'refresh' },
};

let backend = null;
async function startBackend(db, pin, log) {
  const fd = fs.openSync(log, 'a');
  backend = spawn(PY, [`${E}/scripts/run_backend.py`], { cwd: BACK, env: env(db, pin), stdio: ['ignore', fd, fd], detached: true });
  fs.appendFileSync(`${E}/logs/pids.txt`, `backend ${backend.pid}\n`);
  for (let i = 0; i < 100; i++) {
    await new Promise((r) => setTimeout(r, 200));
    if (backend.exitCode !== null) throw new Error('backend exited, see ' + log);
    try { if ((await fetch('http://127.0.0.1:8000/health')).ok) return; } catch {}
  }
  throw new Error('backend not ready');
}
async function stopBackend() {
  if (!backend) return;
  const done = new Promise((r) => backend.on('exit', r));
  if (backend.exitCode === null && backend.signalCode === null) { process.kill(-backend.pid, 'SIGTERM'); await done; }
  backend = null;
}

const extract = () => {
  const main = document.querySelector('main');
  const rect = (el) => { const r = el.getBoundingClientRect(); return { x: r.x, y: r.y + scrollY, w: r.width, h: r.height }; };
  const metrics = (el) => { const cs = getComputedStyle(el); return { text: el.textContent, fontSize: cs.fontSize, color: cs.color,
    scrollWidth: el.scrollWidth, clientWidth: el.clientWidth, scrollHeight: el.scrollHeight, clientHeight: el.clientHeight,
    overflow: cs.overflow, textOverflow: cs.textOverflow, lineClamp: cs.webkitLineClamp, whiteSpace: cs.whiteSpace, rect: rect(el) }; };
  const nodes = [...document.querySelectorAll('[data-testid="cash-floor-gap-notice"]')];
  const notice = { count: nodes.length, paragraphs: nodes[0] ? [...nodes[0].querySelectorAll('p')].map(metrics) : [],
    insideDetails: !!nodes[0]?.closest('details,dialog'), collapsibles: nodes[0] ? nodes[0].querySelectorAll('details,button,[aria-expanded]').length : null };
  const paragraphs = [...document.querySelectorAll('main p, main li, main td, main h2, main h3, [role="dialog"] p, [role="dialog"] li')]
    .filter((e) => e.getClientRects().length).map((e) => ({ tag: e.tagName, ...metrics(e) }));
  const clipped = [...document.querySelectorAll('body *')].filter((e) => !e.closest('nextjs-portal') && e.getClientRects().length && e.clientWidth > 0
    && (e.scrollWidth > e.clientWidth + 1 || (e.scrollHeight > e.clientHeight + 1 && getComputedStyle(e).overflowY !== 'visible')))
    .map((e) => ({ tag: e.tagName, cls: String(e.className).slice(0, 80), sw: e.scrollWidth, cw: e.clientWidth,
      ox: getComputedStyle(e).overflowX, text: e.textContent.slice(0, 60) }));
  const splits = [];
  const walker = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
  let tokens = 0;
  for (let n = walker.nextNode(); n; n = walker.nextNode()) {
    if (n.parentElement.closest('script,style,nextjs-portal')) continue;
    for (const m of n.textContent.matchAll(/\d{4}-\d{2}-\d{2}|[-−]\d[\d,]*(\.\d+)?%?/g)) {
      const chars = [...m[0]].map((c, i) => { const q = document.createRange(); q.setStart(n, m.index + i); q.setEnd(n, m.index + i + 1);
        const b = q.getBoundingClientRect(); return [c, Math.round(b.top), b.width]; });
      if (chars.every((c) => c[2] === 0)) continue;
      tokens++;
      const first = chars[0][1];
      if (chars.some((c) => Math.abs(c[1] - first) > 4)) {
        splits.push({ token: m[0], firstLine: chars.filter((c) => Math.abs(c[1] - first) <= 4).map((c) => c[0]).join(''),
          around: n.textContent.slice(Math.max(0, m.index - 20), m.index + m[0].length + 10),
          where: n.parentElement.closest('div.grid') ? 'ledger-field-grid' : n.parentElement.closest('[data-testid]')?.dataset.testid || n.parentElement.tagName });
      }
    }
  }
  const boxes = [...document.querySelectorAll('main p, main li, main h1, main h2, main h3, main table')].filter((e) => e.getClientRects().length);
  const overlaps = [];
  for (let i = 0; i < boxes.length; i++) for (let j = i + 1; j < boxes.length; j++) {
    const a = boxes[i], b = boxes[j]; if (a.contains(b) || b.contains(a)) continue;
    const p = a.getBoundingClientRect(), q = b.getBoundingClientRect();
    const w = Math.min(p.right, q.right) - Math.max(p.left, q.left), h = Math.min(p.bottom, q.bottom) - Math.max(p.top, q.top);
    if (w > 1 && h > 1) overlaps.push([a.textContent.slice(0, 30), b.textContent.slice(0, 30), Math.round(w), Math.round(h)]);
  }
  return { page: { scrollWidth: document.documentElement.scrollWidth, clientWidth: document.documentElement.clientWidth },
    mainText: main.innerText, bodyText: document.body.innerText, notice, paragraphs, clipped, dateOrNegativeTokens: tokens, splits, overlaps,
    testids: [...document.querySelectorAll('[data-testid]')].map((e) => e.dataset.testid) };
};

// The short "execution date" field of each ledger row (DirectiveLedger grid, second span).
const ledgerFields = () => [...document.querySelectorAll('main li div.grid')].map((grid) => {
  const spans = [...grid.children];
  const el = spans.find((s) => s.textContent.includes('預定執行日'));
  if (!el) return { gridText: grid.textContent, missingField: true };
  const range = document.createRange(); range.selectNodeContents(el);
  const tops = [...new Set([...range.getClientRects()].filter((r) => r.width > 0).map((r) => Math.round(r.top)))];
  const walker = document.createTreeWalker(el, NodeFilter.SHOW_TEXT);
  const chars = [];
  for (let n = walker.nextNode(); n; n = walker.nextNode()) for (let i = 0; i < n.textContent.length; i++) {
    const q = document.createRange(); q.setStart(n, i); q.setEnd(n, i + 1); const b = q.getBoundingClientRect();
    chars.push({ c: n.textContent[i], top: Math.round(b.top), left: b.left, right: b.right, width: b.width });
  }
  const lines = [];
  for (const ch of chars) { const l = lines.find((x) => Math.abs(x.top - ch.top) <= 4); if (l) l.text += ch.c; else lines.push({ top: ch.top, text: ch.c }); }
  const r = el.getBoundingClientRect(), g = grid.getBoundingClientRect();
  const date = el.textContent.match(/\d{4}-\d{2}-\d{2}/)?.[0];
  const overlapsSibling = spans.filter((s) => s !== el).some((s) => { const q = s.getBoundingClientRect();
    return Math.min(r.right, q.right) - Math.max(r.left, q.left) > 1 && Math.min(r.bottom, q.bottom) - Math.max(r.top, q.top) > 1; });
  return { row: grid.closest('li').querySelector('span.font-medium')?.textContent, text: el.textContent, innerText: el.innerText,
    lineBoxes: tops.length, lineTexts: lines.map((l) => l.text), date: date || null, dateSplit: date ? !lines.some((l) => l.text.includes(date)) : null,
    zeroWidthChars: chars.filter((c) => c.width === 0 && c.c.trim()).map((c) => c.c),
    scrollWidth: el.scrollWidth, clientWidth: el.clientWidth, overflow: getComputedStyle(el).overflow,
    outsideGrid: r.right > g.right + 1 || r.left < g.left - 1, overlapsSibling };
});

(async () => {
  const only = process.argv.slice(2);
  const browser = await chromium.launch({ executablePath: EXEC });
  const all = fs.existsSync(`${E}/logs/results.json`) && only.length ? JSON.parse(fs.readFileSync(`${E}/logs/results.json`)) : {};
  for (const [name, sc] of Object.entries(SCENARIOS)) {
    if (only.length && !only.includes(name)) continue;
    for (const [width, tag] of [[1440, 'desktop'], [375, 'mobile375']]) {
      const key = `${name}-${tag}${process.env.FIRSTVIEW ? '-firstview' : ''}`;
      const db = `${E}/data/${key}.db`;
      for (const s of ['', '-wal', '-shm']) fs.rmSync(db + s, { force: true });
      const log = { steps: [], console: [], pageErrors: [], failed: [], captures: {} };
      all[key] = log;
      let context;
      try {
        execFileSync(PY, [`${E}/scripts/seed.py`, name, db, sc.last], { cwd: BACK, env: env(db, sc.pin), stdio: ['ignore', 'ignore', 'pipe'] });
        fs.rmSync(`${E}/logs/backend-${key}.log`, { force: true });
        await startBackend(db, sc.pin, `${E}/logs/backend-${key}.log`);
        context = await browser.newContext({ viewport: { width, height: width === 375 ? 812 : 900 }, deviceScaleFactor: 2 });
        const page = await context.newPage();
        const api = [];
        const t0 = Date.now();
        log.timing = [];
        page.on('request', (r) => { if (r.url().endsWith('/api/playbook/today') && r.method() === 'GET') log.timing.push(`start ${Date.now() - t0}`); });
        page.on('requestfinished', (r) => { if (r.url().endsWith('/api/playbook/today') && r.method() === 'GET') log.timing.push(`finished ${Date.now() - t0}`); });
        if (process.env.FIRSTVIEW) {
          // Auxiliary view only: replay the first /today answer to every later request of this page.
          let first = null;
          await page.route('**/api/playbook/today', async (route) => {
            if (route.request().method() !== 'GET') return route.continue();
            if (first === null) { const res = await route.fetch(); first = { response: res, body: await res.body() }; }
            await route.fulfill({ response: first.response, body: first.body });
          });
        }
        page.on('console', (m) => { if (['error', 'warning'].includes(m.type())) log.console.push(`[${m.type()}] ${m.text()}`); });
        page.on('pageerror', (e) => log.pageErrors.push(e.message));
        page.on('requestfailed', (r) => log.failed.push(`${r.method()} ${r.url()} ${r.failure()?.errorText}`));
        page.on('response', async (r) => {
          if (r.status() >= 400) log.failed.push(`${r.status()} ${r.url()}`);
          if (r.url().includes('/api/') && r.request().method() !== 'OPTIONS') {
            const entry = { method: r.request().method(), url: r.url().replace(/^http:\/\/[^/]+/, ''), status: r.status(), body: null };
            api.push(entry); entry.body = await r.json().catch(() => null);
          }
        });
        const shot = async (label, extra) => {
          await page.waitForLoadState('networkidle'); await page.waitForTimeout(1200);
          await page.addStyleTag({ content: 'nextjs-portal{display:none !important}' });
          const dom = await page.evaluate(extract);
          await page.screenshot({ path: `${E}/shots/${key}-${label}.png`, fullPage: !extra?.viewportOnly });
          fs.writeFileSync(`${E}/api/${key}-${label}.json`, JSON.stringify(api, null, 1));
          log.captures[label] = { dom, apiCount: api.length, dbRows: rows(db), ledger: {} };
          if (tag === 'mobile375' && !extra?.viewportOnly) {
            for (const w of [360, 375, 390]) {
              await page.setViewportSize({ width: w, height: 812 }); await page.waitForTimeout(300);
              const fields = await page.evaluate(ledgerFields);
              const d = await page.evaluate(extract);
              log.captures[label].ledger[w] = { fields, splits: d.splits, page: d.page, clipped: d.clipped, overlaps: d.overlaps };
              if (fields.length) await page.locator('main ul:has(li div.grid), main ol:has(li div.grid)').first()
                .screenshot({ path: `${E}/shots/${key}-${label}-ledger${w}.png` });
            }
            await page.setViewportSize({ width: 375, height: 812 });
          }
        };
        await page.goto('http://localhost:3000/playbook', { waitUntil: 'networkidle' });
        await page.locator('[data-testid="cash-floor-gap-notice"]').waitFor({ timeout: 90000 });
        await shot('a');
        if (sc.flow === 'refresh' && !process.env.FIRSTVIEW) { await page.reload({ waitUntil: 'networkidle' }); await page.locator('[data-testid="cash-floor-gap-notice"]').waitFor(); await shot('b-reload'); }
        if (sc.flow === 'confirm') {
          await page.getByRole('heading', { name: '確認規則集' }).waitFor();
          await page.locator('main input[type="text"]').fill('1000000');
          await page.getByRole('button', { name: '確認規則集並設定資本額' }).click();
          await page.waitForTimeout(2500); await shot('b-confirmed');
          await page.reload({ waitUntil: 'networkidle' }); await page.locator('[data-testid="cash-floor-gap-notice"]').waitFor(); await shot('c-reload');
        }
        if (sc.flow === 'exit') {
          await page.getByRole('button', { name: '全部出清', exact: true }).first().click();
          for (const box of await page.locator('[role="dialog"] input[type="checkbox"]').all()) await box.check();
          await page.getByRole('button', { name: '我已閱讀，繼續' }).click();
          await shot('x-dialog', { viewportOnly: true });
          await page.getByRole('button', { name: '確認送出全部出清' }).click();
          await page.waitForTimeout(3000); await shot('b-receipt');
          await page.reload({ waitUntil: 'networkidle' });
          await page.locator('[data-testid="cash-floor-gap-notice"]').waitFor();
          await shot('c-frozen');
        }
      } catch (e) {
        log.steps.push(`ERROR ${e.message.slice(0, 900)}`);
        console.error(key, e.message.slice(0, 900));
      } finally {
        if (context) await context.close();
        await stopBackend();
      }
      console.log('done', key);
      fs.writeFileSync(`${E}/logs/results.json`, JSON.stringify(all, null, 1));
    }
  }
  await browser.close();
  fs.writeFileSync(`${E}/logs/provenance.json`, JSON.stringify({ playwright: PW_RESOLVED, chromium: REAL_EXEC, version: require('playwright/package.json').version }));
})();

function rows(db) {
  const code = "import sqlite3,sys,json;c=sqlite3.connect('file:'+sys.argv[1]+'?mode=ro',uri=True);print(json.dumps(c.execute('select id,symbol,batch_no,action,shares,rule_id,data_date,execution_date,status,settled from playbook_directives order by id').fetchall()))";
  return JSON.parse(execFileSync(PY, ['-c', code, db]).toString());
}
