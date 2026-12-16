// e2e-fallback runner for fix/usability-small-ui. Facts only, no verdicts.
const PW = process.env.PW_MODULE || 'playwright';
const EXEC = process.env.PW_CHROME;
const OUT = process.env.OUT_DIR;
const BASE = process.env.BASE_URL || 'http://127.0.0.1:3000';
const API = process.env.API_URL || 'http://127.0.0.1:8000';
const TRUSTED_PREFIX = process.env.TRUSTED_PREFIX || '/opt/';
const assertTrusted = (label, p) => {
  if (typeof p !== 'string' || !p.startsWith(TRUSTED_PREFIX)) {
    console.error(`e2e-fallback: ABORT -- untrusted ${label}\n  resolved to: ${p}\n  expected under: ${TRUSTED_PREFIX}`);
    process.exit(1);
  }
};
const PW_RESOLVED = require.resolve(PW);
assertTrusted('playwright module', PW_RESOLVED);
assertTrusted('chromium executable', EXEC);
const { chromium } = require(PW);
const fs = require('fs');
const provenance = { playwrightModule: PW_RESOLVED, chromiumExecutable: EXEC, trustedPrefix: TRUSTED_PREFIX };
const HDR = { 'X-Stock-Desk-Client': '1', 'Content-Type': 'application/json' };
const BLOCKED = /\/api\/playbook\/(rebalance|emergency-exit|settle)/;

async function newCtx(browser, width) {
  const ctx = await browser.newContext({ viewport: { width, height: width === 375 ? 812 : 900 }, deviceScaleFactor: 2 });
  const log = { consoleErrors: [], apiGE400: [], failedRequests: [], blockedAttempts: [] };
  await ctx.route(BLOCKED, (route) => { log.blockedAttempts.push(route.request().method() + ' ' + route.request().url()); route.abort(); });
  const page = await ctx.newPage();
  page.on('console', (m) => { if (m.type() === 'error') log.consoleErrors.push(m.text() + ' @ ' + (m.location().url || '')); });
  page.on('pageerror', (e) => log.consoleErrors.push('pageerror: ' + e.message));
  page.on('requestfailed', (r) => log.failedRequests.push(`${r.url()} ${r.failure()?.errorText}`));
  page.on('response', (r) => { if (r.status() >= 400) log.apiGE400.push(`${r.status()} ${r.request().method()} ${r.url()}`); });
  return { ctx, page, log };
}
const settle = (p) => p.waitForLoadState('networkidle').catch(() => {});
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

async function measureRules(page) {
  return page.evaluate(() => {
    const el = document.getElementById('alert-rules');
    if (!el) return { found: false, scrollY: window.scrollY, url: location.href };
    const r = el.getBoundingClientRect();
    return { found: true, topRelViewport: r.top, scrollY: window.scrollY, innerHeight: window.innerHeight,
      docHeight: document.documentElement.scrollHeight, scrollMarginTop: getComputedStyle(el).scrollMarginTop, url: location.href };
  });
}

async function c1(browser, w, shots, result) {
  const { ctx, page, log } = await newCtx(browser, w);
  const out = { states: {} };
  const settleState = async (name) => {
    await page.goto(BASE + '/', { waitUntil: 'networkidle' }); await sleep(1500);
    const strip = await page.evaluate(() => {
      const links = [...document.querySelectorAll('a')].filter((a) => /管理警示規則|去設定/.test(a.textContent));
      return links.map((a) => ({ text: a.textContent.trim(), href: a.getAttribute('href') }));
    });
    const bodyText = await page.evaluate(() => document.body.innerText);
    const hit = ['尚未設定警示規則', '排程目前未啟用，警示評估暫不會更新'].filter((t) => bodyText.includes(t));
    const pend = bodyText.match(/[^\n]*待處理[^\n]*/g);
    await page.screenshot({ path: `${OUT}/c1-${w}-home-${name}.png` });
    const s = { links: strip, matchedCopy: hit, pendingLines: pend };
    const link = page.locator('a', { hasText: /管理警示規則|去設定/ }).first();
    if (await link.count()) {
      await link.click();
      await page.waitForURL(/\/settings/); await settle(page); await sleep(1500);
      s.afterClick = await measureRules(page);
      await page.screenshot({ path: `${OUT}/c1-${w}-landing-${name}.png` });
      // also re-measure after extra wait to detect late layout shift
      await sleep(2500);
      s.afterClickLater = await measureRules(page);
    } else s.afterClick = 'no link present in this state';
    out.states[name] = s;
  };
  const ackAll = async () => {
    const ev = await (await page.request.get(API + '/api/alerts/events')).json();
    for (const e of ev.items || []) if (!e.acknowledged) await page.request.post(`${API}/api/alerts/events/${e.id}/ack`, { headers: HDR });
  };
  const setAlertsEnabled = async (enabled) => {
    const r = await page.request.put(API + '/api/settings', { headers: HDR, data: { alerts: { enabled, evaluation_interval_minutes: 60, cooldown_minutes: 60, notify_webhooks: true } } });
    return r.status();
  };
  await settleState('1-rules-no-events');
  out.evaluateStatus = (await page.request.post(API + '/api/alerts/evaluate', { headers: HDR })).status();
  await settleState('2-pending-events');
  // direct /settings without hash (rules exist, events pending)
  await page.goto(BASE + '/settings', { waitUntil: 'networkidle' });
  const probes = [];
  for (const ms of [0, 800, 2000, 4000]) { await sleep(ms); probes.push({ afterExtraWaitMs: ms, m: await measureRules(page) }); }
  out.directSettingsNoHash = probes;
  await page.screenshot({ path: `${OUT}/c1-${w}-settings-nohash.png` });
  await ackAll();
  out.putSettingsDisabledStatus = await setAlertsEnabled(false);
  await settleState('3-scheduler-disabled');
  out.putSettingsEnabledStatus = await setAlertsEnabled(true);
  const rules = await (await page.request.get(API + '/api/alerts')).json();
  const list = rules.items || rules.rules || rules;
  out.rulesBeforeDelete = Array.isArray(list) ? list.length : 'unknown shape: ' + Object.keys(rules);
  if (Array.isArray(list)) for (const r of list) await page.request.delete(`${API}/api/alerts/${r.id}`, { headers: HDR });
  await page.request.post(API + '/api/alerts/evaluate', { headers: HDR });
  await settleState('4-no-rules');
  result.c1 = out; result.c1Log = log;
  await ctx.close();
}

async function b5(browser, w, result) {
  const { ctx, page, log } = await newCtx(browser, w);
  const out = { steps: [] };
  await page.goto(BASE + '/positions', { waitUntil: 'networkidle' });
  await page.getByRole('button', { name: '新增', exact: true }).click();
  await sleep(800);
  const read = () => page.evaluate(() => {
    const g = (id) => { const e = document.getElementById(id); return e ? e.value : null; };
    const sel = (id) => { const e = document.getElementById(id); return e && e.selectedOptions[0] ? e.selectedOptions[0].textContent.trim() : null; };
    return { market: g('market'), marketText: sel('market'), instrument_type: g('instrument_type'), currency: g('currency'), currencyText: sel('currency'),
      quantity: g('quantity'), price: ['avg_cost','cost','price','entry_price'].map((k)=>[k,g(k)]).filter(([,v])=>v!==null) };
  });
  const step = async (label, fn) => { if (fn) await fn(); await sleep(300); const v = await read(); out.steps.push({ label, ...v });
    await page.screenshot({ path: `${OUT}/b5-${w}-${label.split(' ')[0]}.png` }); };
  out.formFieldIds = await page.evaluate(() => [...document.querySelectorAll('form input, form select, form textarea')].map((e) => ({ id: e.id, name: e.name, type: e.type, value: e.value })));
  await step('0-initial');
  await step('a-select-TW', () => page.selectOption('#market', 'TW'));
  await step('b-switch-US', () => page.selectOption('#market', 'US'));
  // fresh form for (c)
  await page.reload({ waitUntil: 'networkidle' });
  await page.getByRole('button', { name: '新增', exact: true }).click(); await sleep(800);
  await step('c1-fresh-select-TW', () => page.selectOption('#market', 'TW'));
  await step('c2-user-picks-USD', () => page.selectOption('#currency', 'USD'));
  await step('c3-market-back-US', () => page.selectOption('#market', 'US'));
  await step('c4-market-TW-again', () => page.selectOption('#market', 'TW'));
  // also: user picks TWD while market US, then market change
  await page.reload({ waitUntil: 'networkidle' });
  await page.getByRole('button', { name: '新增', exact: true }).click(); await sleep(800);
  await step('c5-fresh-select-US', () => page.selectOption('#market', 'US'));
  await step('c6-user-picks-TWD', () => page.selectOption('#currency', 'TWD'));
  await step('c7-market-TW', () => page.selectOption('#market', 'TW'));
  await step('c8-market-US', () => page.selectOption('#market', 'US'));
  result.b5 = out; result.b5Log = log;
  await ctx.close();
}

async function c4(browser, w, result) {
  const { ctx, page, log } = await newCtx(browser, w);
  const out = {};
  const pickerVisible = () => page.evaluate(() => document.body.innerText.includes('查無此代號對應的市場，請手動選擇。'));
  await page.goto(BASE + '/', { waitUntil: 'networkidle' }); await sleep(1000);
  out.homePath = new URL(page.url()).pathname;
  const input = page.getByRole('combobox').first();
  out.inputVisible = await input.isVisible();
  await input.fill('ZZZZ9'); await input.press('Enter'); await sleep(2500);
  out.onHome_afterEnter = { path: new URL(page.url()).pathname, pickerVisible: await pickerVisible() };
  await page.screenshot({ path: `${OUT}/c4-${w}-1-picker-on-home.png` });
  out.pickerText = await page.evaluate(() => { const m = [...document.querySelectorAll('span')].find((s) => s.textContent.includes('查無此代號')); return m ? m.parentElement.innerText : null; });
  // navigate to another page via client-side nav link
  const nav = page.locator('a[href="/positions"]').first();
  if (await nav.count() && await nav.isVisible()) { await nav.click(); out.navMethod = 'click a[href=/positions]'; }
  else { out.navMethod = 'link not visible; using history push via page.evaluate'; await page.evaluate(() => { window.next ? window.next.router.push('/positions') : history.pushState({}, '', '/positions'); }); }
  await page.waitForURL(/\/positions/).catch(() => {}); await settle(page); await sleep(1000);
  out.onPositions = { path: new URL(page.url()).pathname, pickerVisible: await pickerVisible() };
  await page.screenshot({ path: `${OUT}/c4-${w}-2-other-page.png` });
  const back = page.locator('a[href="/"]').first();
  if (await back.count() && await back.isVisible()) { await back.click(); out.backMethod = 'click a[href=/]'; }
  else { await page.goBack(); out.backMethod = 'history back'; }
  await page.waitForURL((u) => u.pathname === '/').catch(() => {}); await settle(page); await sleep(1500);
  out.backHome = { path: new URL(page.url()).pathname, pickerVisible: await pickerVisible() };
  await page.screenshot({ path: `${OUT}/c4-${w}-3-back-home.png` });
  // control: picker still works on same page after re-open
  await page.getByRole('combobox').first().fill('ZZZZ9'); await page.getByRole('combobox').first().press('Enter'); await sleep(2500);
  out.reopenOnHome = { pickerVisible: await pickerVisible() };
  await page.screenshot({ path: `${OUT}/c4-${w}-4-reopen.png` });
  result.c4 = out; result.c4Log = log;
  await ctx.close();
}

async function regress(browser, w, result) {
  const { ctx, page, log } = await newCtx(browser, w);
  const pages = ['/', '/position/2330?market=TW', '/playbook', '/positions', '/settings', '/backtest'];
  const per = {};
  for (const p of pages) {
    const before = { c: log.consoleErrors.length, a: log.apiGE400.length };
    await page.goto(BASE + p, { waitUntil: 'networkidle' }); await sleep(1500);
    per[p] = { newConsoleErrors: log.consoleErrors.slice(before.c), newApiGE400: log.apiGE400.slice(before.a) };
    await page.screenshot({ path: `${OUT}/reg-${w}-${p.replace(/[^a-z0-9]+/gi, '_')}.png`, fullPage: true });
  }
  result.regress = per; result.regressLog = log;
  await ctx.close();
}

(async () => {
  const w = Number(process.env.WIDTH);
  const browser = await chromium.launch({ executablePath: EXEC });
  const result = { provenance, width: w, browserVersion: browser.version() };
  await b5(browser, w, result); await c4(browser, w, result); await regress(browser, w, result);
  await c1(browser, w, null, result); // last: it deletes the demo alert rules
  fs.writeFileSync(`${OUT}/measurements-${w}.json`, JSON.stringify(result, null, 2));
  console.log(JSON.stringify(result, null, 2));
  await browser.close();
})();
