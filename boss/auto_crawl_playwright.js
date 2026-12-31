/**
 * BOSS直聘 - 广州爬虫岗位 全自动采集(Playwright 版,独立运行,无需 agent)
 *
 * 用法: node auto_crawl.js
 * 前提:
 *   1. js-reverse MCP 的 Chrome 已关闭(否则 profile 被锁)
 *   2. 该 profile 登录过 BOSS 直聘(登录态在持久 profile 里)
 *
 * 原理(风控适配,实验实证):
 *   - __zp_stoken__ 有 ~3分钟/~5次 请求窗口,过期即 code=37 环境异常
 *   - 唯一稳定换新方式 = 加载页面让页面 JS 自己轮换 stoken
 *   - 所以循环: 开新标签(加载搜索页) → 页内连续 fetch 几条 → 关标签
 *   - 每个请求带 token/zp_token/traceId 头 + 4-6 秒人速间隔
 *
 * 页内采集函数通过 page.evaluate(fn, args) 传函数对象+参数,无字符串拼接。
 */
const fs = require('fs');
const path = require('path');
const { chromium } = require('playwright-core');

const HERE = __dirname;
const CONFIG = {
  chromePath: 'C:\\Program Files\\Google\\Chrome\\Application\\chrome.exe',
  profileDir: 'C:\\Users\\lijinghao\\.cache\\chrome-devtools-mcp\\chrome-profile',
  searchUrl: 'https://www.zhipin.com/web/geek/job?query=%E7%88%AC%E8%99%AB&city=101280100',
  listPages: [8, 9, 10, 11, 12, 13, 14, 15, 1], // 需要刷新 securityId 的列表页
  listPerSession: 3,
  detailPerSession: 8,
  settleMs: 4500,          // 页面加载后安顿(等初始化请求+stoken轮换)
  sessionCooldown: [2500, 4500],
};
const rand = (a, b) => a + Math.floor(Math.random() * (b - a));
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
const log = (msg) => console.log(`[${new Date().toLocaleTimeString()}] ${msg}`);

// ---------------- 页内采集函数(在浏览器 main world 执行;不引用任何闭包变量,数据全走参数) ----------------
async function LIST_BODY(pages) {
  const sleep = (ms) => new Promise(r => setTimeout(r, ms));
  const getCookie = (name) => { try { return (document.cookie.match(new RegExp('(?:^|;\\s*)' + name + '=([^;]*)')) || [])[1]; } catch (e) { return undefined; } };
  const pageToken = ((window._PAGE || {}).token || '').split('|')[0];
  const bst = getCookie('bst');
  const rand = (a, b) => a + Math.floor(Math.random() * (b - a));
  const out = { pages: [], error: null };
  for (const page of pages) {
    const body = new URLSearchParams({ page: String(page), pageSize: '15', city: '101280100', query: '爬虫', expectInfo: '', multiSubway: '', multiBusinessDistrict: '', position: '', jobType: '', salary: '', experience: '', degree: '', industry: '', scale: '', stage: '', scene: '1', encryptExpectId: '' }).toString();
    const resp = await fetch('https://www.zhipin.com/wapi/zpgeek/search/joblist.json?_=' + Date.now(), {
      method: 'POST', credentials: 'same-origin',
      headers: { 'accept': 'application/json, text/plain, */*', 'content-type': 'application/x-www-form-urlencoded', 'x-requested-with': 'XMLHttpRequest', 'token': pageToken, 'zp_token': bst, 'traceid': 'F-' + Math.random().toString(36).slice(2, 26) },
      body,
    });
    const json = await resp.json().catch(() => null);
    if (!json || json.code !== 0) { out.error = { page, code: json && json.code, msg: json && json.message }; break; }
    const zd = json.zpData;
    out.pages.push({ page, lid: zd.lid, jobs: (zd.jobList || []).map(j => ({ securityId: j.securityId, itemId: j.itemId, encryptJobId: j.encryptJobId })) });
    await sleep(rand(4000, 5500));
  }
  return out;
}

async function DETAIL_BODY(targets) {
  const sleep = (ms) => new Promise(r => setTimeout(r, ms));
  const getCookie = (name) => { try { return (document.cookie.match(new RegExp('(?:^|;\\s*)' + name + '=([^;]*)')) || [])[1]; } catch (e) { return undefined; } };
  const pageToken = ((window._PAGE || {}).token || '').split('|')[0];
  const bst = getCookie('bst');
  const rand = (a, b) => a + Math.floor(Math.random() * (b - a));
  const out = { details: [], errors: [] };
  for (const t of targets) {
    const url = 'https://www.zhipin.com/wapi/zpgeek/job/detail.json?securityId=' + encodeURIComponent(t.securityId) + '&lid=' + encodeURIComponent('7FgQobL6jfc.search.' + (t.itemId || 1)) + '&_=' + Date.now();
    const resp = await fetch(url, {
      method: 'GET', credentials: 'same-origin',
      headers: { 'accept': 'application/json, text/plain, */*', 'x-requested-with': 'XMLHttpRequest', 'token': pageToken, 'zp_token': bst, 'traceid': 'F-' + Math.random().toString(36).slice(2, 26) },
    });
    const json = await resp.json().catch(() => null);
    if (!json || json.code !== 0) {
      out.errors.push({ encryptJobId: t.encryptJobId, code: json && json.code, msg: json && json.message });
      if (json && json.code === 37) break; // 环境异常:本会话窗口耗尽,跳出换新会话
      continue; // code 17 等:单条失效(securityId 过期/职位下线),跳过继续
    }
    const zd = json.zpData || {};
    const ji = zd.jobInfo || {}, bc = zd.brandComInfo || {}, boss = zd.bossInfo || {};
    out.details.push({ encryptJobId: t.encryptJobId, jd: ji.postDescription || '', address: ji.address || '', lon: ji.longitude, lat: ji.latitude, showSkills: ji.showSkills || [], recruitmentCountDesc: ji.recruitmentCountDesc || '', brandName: bc.brandName || '', scaleName: bc.scaleName || '', stageName: bc.stageName || '', industryName: bc.industryName || '', bossName: boss.name || '', bossTitle: boss.title || '' });
    await sleep(rand(3800, 5200));
  }
  return out;
}

// ---------------- 进度管理(断点续采) ----------------
function loadDone() {
  const done = new Set();
  for (const f of fs.readdirSync(HERE).filter(f => /^det_|^batch_detail/.test(f))) {
    try { const x = JSON.parse(fs.readFileSync(path.join(HERE, f), 'utf8')); (x.details || []).forEach(t => { if (t.encryptJobId) done.add(t.encryptJobId); }); } catch (e) {}
  }
  try { for (const t of JSON.parse(fs.readFileSync(path.join(HERE, 'detail_auto_results.json'), 'utf8'))) done.add(t.encryptJobId); } catch (e) {}
  try { JSON.parse(fs.readFileSync(path.join(HERE, 'detail_failed.json'), 'utf8')).forEach(x => done.add(x)); } catch (e) {}
  return done;
}
const RESULT_FILE = path.join(HERE, 'detail_auto_results.json');
function appendResults(details) {
  if (!details.length) return;
  let arr = [];
  try { arr = JSON.parse(fs.readFileSync(RESULT_FILE, 'utf8')); } catch (e) {}
  arr = arr.concat(details);
  fs.writeFileSync(RESULT_FILE, JSON.stringify(arr, null, 1));
}

// ---------------- 主流程 ----------------
(async () => {
  const done = loadDone();
  log(`已采 ${done.size}/218,启动 Playwright + 系统 Chrome(同 profile 复用登录态)`);

  const context = await chromium.launchPersistentContext(CONFIG.profileDir, {
    executablePath: CONFIG.chromePath,
    headless: false,
    viewport: null,
    ignoreDefaultArgs: ['--enable-automation'],
    args: ['--disable-blink-features=AutomationControlled', '--no-first-run', '--disable-infobars', '--test-type'],
  });
  log('浏览器就绪');

  // 新会话:开标签 -> 加载搜索页(等 BOSS 的 _security_check 客户端跳转完成) -> 安顿
  async function newSession() {
    const page = await context.newPage();
    await page.goto(CONFIG.searchUrl, { waitUntil: 'domcontentloaded', timeout: 30000 });
    // BOSS 会 location.replace 到 /web/geek/jobs?_security_check=...,必须等跳转完成再 evaluate
    try {
      await page.waitForURL('**/web/geek/jobs**', { timeout: 20000 });
    } catch (e) { /* 个别情况无跳转,容忍 */ }
    await page.waitForLoadState('domcontentloaded', { timeout: 15000 }).catch(() => {});
    await page.waitForTimeout(CONFIG.settleMs);
    return page;
  }
  const cooldown = () => sleep(rand(...CONFIG.sessionCooldown));

  // ---- 第 1 步:刷新列表页 securityId ----
  const targets = [];
  for (const f of ['targets_p234.json', 'targets_p567.json']) {
    try { for (const t of JSON.parse(fs.readFileSync(path.join(HERE, f), 'utf8'))) { if (!done.has(t.encryptJobId)) targets.push(t); } } catch (e) {}
  }
  log(`既有待采 ${targets.length} 条;开始刷新列表页 ${CONFIG.listPages.join(',')}`);

  for (let i = 0; i < CONFIG.listPages.length; i += CONFIG.listPerSession) {
    const pages = CONFIG.listPages.slice(i, i + CONFIG.listPerSession);
    let result = null;
    for (let attempt = 0; attempt < 3; attempt++) {
      const page = await newSession();
      try {
        result = await page.evaluate(LIST_BODY, pages);
      } catch (e) { log(`列表会话异常: ${e.message}`); }
      await page.close();
      if (result && !result.error) break;
      if (result && result.error) log(`列表刷新失败(第${attempt + 1}次): ${JSON.stringify(result.error)}`);
      await cooldown();
    }
    if (result && !result.error) {
      for (const p of result.pages) {
        const fresh = p.jobs.filter(j => !done.has(j.encryptJobId));
        targets.push(...fresh);
        log(`列表 page=${p.page}: ${p.jobs.length} 条(新增待采 ${fresh.length})`);
      }
    } else {
      log(`跳过列表页 ${pages.join(',')} (3 次失败)`);
    }
    await cooldown();
  }
  log(`详情队列共 ${targets.length} 条`);

  // ---- 第 2 步:批量采详情 ----
  let success = 0;
  let err37 = 0;
  const failed17 = new Set();
  for (let i = 0; i < targets.length; i += CONFIG.detailPerSession) {
    const batch = targets.slice(i, i + CONFIG.detailPerSession);
    let result = null;
    for (let attempt = 0; attempt < 3; attempt++) {
      const page = await newSession();
      try {
        result = await page.evaluate(DETAIL_BODY, batch);
      } catch (e) { log(`详情会话异常: ${e.message}`); }
      await page.close();
      if (result && (result.details.length > 0 || attempt === 2)) {
        appendResults(result.details);
        success += result.details.length;
        result.details.forEach(d => done.add(d.encryptJobId));
        break;
      }
      await cooldown();
    }
    if (result && result.errors) {
      for (const e of result.errors) {
        if (e.code === 17) failed17.add(e.encryptJobId);
        if (e.code === 37) err37++;
      }
    }
    log(`进度: ${Math.min(i + batch.length, targets.length)}/${targets.length}(本会话+${result ? result.details.length : 0})`);
    await cooldown();
  }
  if (failed17.size) fs.writeFileSync(path.join(HERE, 'detail_failed.json'), JSON.stringify([...failed17]));
  log(`===== 完成 =====`);
  log(`本轮成功 ${success} 条;code17 失效 ${failed17.size} 条;37 触发 ${err37} 次(均换会话恢复)`);
  log(`总进度: ${done.size}/218`);
  log(`下一步: python export_excel.py 生成 Excel`);
  await context.close();
})().catch((e) => { log('致命错误: ' + e.message); process.exit(1); });
