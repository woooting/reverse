/**
 * BOSS直聘 - 广州爬虫岗位 全自动采集(裸 CDP 版,独立运行,无需 agent)
 *
 * 用法: node auto_crawl.js
 * 前提:
 *   1. 没有其他 Chrome 实例占用该 profile(js-reverse 的 Chrome / Playwright 版需先关闭)
 *   2. 该 profile 登录过 BOSS 直聘
 *
 * 为什么不用 Playwright(实证):
 *   - Playwright 常驻启用 CDP Runtime/Page/Network Domain 监听
 *   - BOSS 的反调试能检测到 -> 页面加载后主动跳 about:blank 拒绝服务
 *   - js-reverse 模式(按需 Runtime.evaluate,无常驻 Domain)不触发检测
 *   - 本脚本复刻 js-reverse 模式:只在 evaluate 时发 Runtime.evaluate 指令
 *
 * 风控适配(实验实证):
 *   - __zp_stoken__ 约 3 分钟/5 次请求窗口,过期 code=37
 *   - 换新 stoken 唯一稳定通路 = 重新加载页面(JS 自动轮换)
 *   - 循环: 开新标签 -> 等页面稳定(URL 到 /web/geek/jobs) -> 页内连采 -> 关标签
 */
const { spawn } = require('child_process');
const fs = require('fs');
const path = require('path');

const HERE = __dirname;
const CONFIG = {
  chromePath: 'C:\\Program Files\\Google\\Chrome\\Application\\chrome.exe',
  profileDir: 'C:\\Users\\lijinghao\\.cache\\chrome-devtools-mcp\\chrome-profile',
  port: 9223,
  searchUrl: 'https://www.zhipin.com/web/geek/job?query=%E7%88%AC%E8%99%AB&city=101280100',
  // 多关键词覆盖:每个词独立搜索,按 encryptJobId 去重合并
  queries: ['爬虫', '数据采集', '网络爬虫', '采集工程师', '数据抓取', '逆向工程师', '爬虫工程师'],
  maxPagesPerQuery: 15,      // BOSS 单词搜索最多翻 ~15 页(resCount 上限约 220)
  listPerSession: 3,
  detailPerSession: 8,
  settleMs: 4500,
  sessionCooldown: [2500, 4500],
};
const rand = (a, b) => a + Math.floor(Math.random() * (b - a));
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
const log = (msg) => console.log(`[${new Date().toLocaleTimeString()}] ${msg}`);

// ---------------- 页内采集函数(toString 拼接注入,数据走参数;体内不引用闭包) ----------------
// tasks: [{page, query}] -> { pages: [{page, query, lid, jobs: [完整字段]}], error }
async function LIST_BODY(tasks) {
  const sleep = (ms) => new Promise(r => setTimeout(r, ms));
  const getCookie = (name) => { try { return (document.cookie.match(new RegExp('(?:^|;\\s*)' + name + '=([^;]*)')) || [])[1]; } catch (e) { return undefined; } };
  const pageToken = ((window._PAGE || {}).token || '').split('|')[0];
  const bst = getCookie('bst');
  const rand = (a, b) => a + Math.floor(Math.random() * (b - a));
  const out = { pages: [], error: null };
  for (const task of tasks) {
    const body = new URLSearchParams({ page: String(task.page), pageSize: '15', city: '101280100', query: task.query, expectInfo: '', multiSubway: '', multiBusinessDistrict: '', position: '', jobType: '', salary: '', experience: '', degree: '', industry: '', scale: '', stage: '', scene: '1', encryptExpectId: '' }).toString();
    const resp = await fetch('https://www.zhipin.com/wapi/zpgeek/search/joblist.json?_=' + Date.now(), {
      method: 'POST', credentials: 'same-origin',
      headers: { 'accept': 'application/json, text/plain, */*', 'content-type': 'application/x-www-form-urlencoded', 'x-requested-with': 'XMLHttpRequest', 'token': pageToken, 'zp_token': bst, 'traceid': 'F-' + Math.random().toString(36).slice(2, 26) },
      body,
    });
    const json = await resp.json().catch(() => null);
    if (!json || json.code !== 0) { out.error = { task, code: json && json.code, msg: json && json.message }; break; }
    const zd = json.zpData;
    out.pages.push({
      page: task.page, query: task.query, lid: zd.lid, resCount: zd.resCount, hasMore: zd.hasMore,
      jobs: (zd.jobList || []).map(j => ({
        securityId: j.securityId, itemId: j.itemId, encryptJobId: j.encryptJobId,
        jobName: j.jobName, salaryDesc: j.salaryDesc, jobLabels: j.jobLabels,
        jobExperience: j.jobExperience, jobDegree: j.jobDegree, skills: j.skills,
        cityName: j.cityName, areaDistrict: j.areaDistrict, businessDistrict: j.businessDistrict,
        brandName: j.brandName, brandScaleName: j.brandScaleName, brandStageName: j.brandStageName,
        brandIndustry: j.brandIndustry, welfareList: j.welfareList,
        bossName: j.bossName, bossTitle: j.bossTitle, encryptBrandId: j.encryptBrandId, gps: j.gps,
      })),
    });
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
    const url = 'https://www.zhipin.com/wapi/zpgeek/job/detail.json?securityId=' + encodeURIComponent(t.securityId) + '&lid=' + encodeURIComponent((t.lid || '7FgQobL6jfc') + '.search.' + (t.itemId || 1)) + '&_=' + Date.now();
    const resp = await fetch(url, {
      method: 'GET', credentials: 'same-origin',
      headers: { 'accept': 'application/json, text/plain, */*', 'x-requested-with': 'XMLHttpRequest', 'token': pageToken, 'zp_token': bst, 'traceid': 'F-' + Math.random().toString(36).slice(2, 26) },
    });
    const json = await resp.json().catch(() => null);
    if (!json || json.code !== 0) {
      out.errors.push({ encryptJobId: t.encryptJobId, code: json && json.code, msg: json && json.message });
      if (json && json.code === 37) break; // 会话窗口耗尽,换会话
      continue; // 单条失效,跳过
    }
    const zd = json.zpData || {};
    const ji = zd.jobInfo || {}, bc = zd.brandComInfo || {}, boss = zd.bossInfo || {};
    out.details.push({ encryptJobId: t.encryptJobId, jd: ji.postDescription || '', address: ji.address || '', lon: ji.longitude, lat: ji.latitude, showSkills: ji.showSkills || [], recruitmentCountDesc: ji.recruitmentCountDesc || '', brandName: bc.brandName || '', scaleName: bc.scaleName || '', stageName: bc.stageName || '', industryName: bc.industryName || '', bossName: boss.name || '', bossTitle: boss.title || '' });
    await sleep(rand(3800, 5200));
  }
  return out;
}
const LIST_FN = (pages) => '(' + LIST_BODY.toString() + ')(' + JSON.stringify(pages) + ')';
const DETAIL_FN = (targets) => '(' + DETAIL_BODY.toString() + ')(' + JSON.stringify(targets) + ')';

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

// ---------------- 极简 CDP 客户端(按需 evaluate,无常驻 Domain -> 不触发 BOSS 反调试) ----------------
class CDP {
  constructor(wsUrl) { this.wsUrl = wsUrl; this.id = 0; this.pending = new Map(); this.ws = null; }
  connect() {
    return new Promise((resolve, reject) => {
      this.ws = new WebSocket(this.wsUrl);
      this.ws.onopen = () => resolve();
      this.ws.onerror = () => reject(new Error('WS 连接失败'));
      this.ws.onmessage = (ev) => {
        const msg = JSON.parse(ev.data);
        if (msg.id && this.pending.has(msg.id)) {
          const { resolve, reject } = this.pending.get(msg.id);
          this.pending.delete(msg.id);
          if (msg.error) reject(new Error(msg.error.message)); else resolve(msg.result);
        }
      };
    });
  }
  send(method, params = {}, sessionId) {
    const id = ++this.id;
    const payload = { id, method, params };
    if (sessionId) payload.sessionId = sessionId;
    this.ws.send(JSON.stringify(payload));
    return new Promise((resolve, reject) => {
      this.pending.set(id, { resolve, reject });
      setTimeout(() => { if (this.pending.has(id)) { this.pending.delete(id); reject(new Error('CDP 超时: ' + method)); } }, 180000);
    });
  }
  close() { try { this.ws.close(); } catch (e) {} }
}

async function startChrome() {
  log('启动 Chrome(复用持久 profile,端口 ' + CONFIG.port + ')...');
  const args = [
    `--remote-debugging-port=${CONFIG.port}`,
    `--user-data-dir=${CONFIG.profileDir}`,
    '--disable-blink-features=AutomationControlled', '--test-type',
    '--no-first-run', '--no-default-browser-check', '--disable-infobars',
    '--password-store=basic', '--use-mock-keychain',
    'about:blank',
  ];
  const proc = spawn(CONFIG.chromePath, args, { detached: true, stdio: 'ignore' });
  proc.unref();
  for (let i = 0; i < 40; i++) {
    try {
      const r = await fetch(`http://127.0.0.1:${CONFIG.port}/json/version`, { signal: AbortSignal.timeout(1000) });
      if (r.ok) { log('Chrome 就绪'); return; }
    } catch (e) { /* 未就绪 */ }
    await sleep(500);
  }
  throw new Error('Chrome 端口未就绪(profile 可能被其他实例占用,请先关闭)');
}

let browser = null;

async function newSession() {
  const { targetId } = await browser.send('Target.createTarget', { url: CONFIG.searchUrl });
  // 等 /json/list 出现该 target,拿 page-level WS(与 js-reverse 等价的连接模式)
  let pageWsUrl = null;
  for (let i = 0; i < 30; i++) {
    const list = await (await fetch(`http://127.0.0.1:${CONFIG.port}/json/list`)).json();
    const hit = list.find(p => p.id === targetId || (p.webSocketDebuggerUrl || '').includes(targetId));
    if (hit) { pageWsUrl = hit.webSocketDebuggerUrl; break; }
    await sleep(500);
  }
  if (!pageWsUrl) throw new Error('未找到 page WS');
  const pws = new CDP(pageWsUrl);
  await pws.connect();
  // 1) 等 document readyState complete
  for (let i = 0; i < 50; i++) {
    try {
      const r = await pws.send('Runtime.evaluate', { expression: 'document.readyState', returnByValue: true });
      if (r.result && r.result.value === 'complete') break;
    } catch (e) { /* context 切换期 */ }
    await sleep(500);
  }
  // 2) 等 BOSS 的客户端安全跳转完成(URL 稳定到 /web/geek/jobs)
  for (let i = 0; i < 25; i++) {
    try {
      const r = await pws.send('Runtime.evaluate', { expression: 'location.href', returnByValue: true });
      if (r.result && String(r.result.value).includes('/web/geek/jobs')) break;
    } catch (e) { /* 跳转期 */ }
    await sleep(700);
  }
  // 3) 安顿:页面初始化请求完成,JS 轮换 stoken
  await sleep(CONFIG.settleMs);
  return { targetId, pws };
}

async function evalInPage(pws, expression) {
  const r = await pws.send('Runtime.evaluate', {
    expression, awaitPromise: true, returnByValue: true,
  });
  if (r.exceptionDetails) throw new Error('页面脚本异常: ' + JSON.stringify(r.exceptionDetails.exception || {}).slice(0, 200));
  return r.result ? r.result.value : undefined;
}

// ---------------- 主流程 ----------------
(async () => {
  const done = loadDone();
  log(`已采 ${done.size}/218`);
  await startChrome();
  const ver = await (await fetch(`http://127.0.0.1:${CONFIG.port}/json/version`)).json();
  browser = new CDP(ver.webSocketDebuggerUrl);
  await browser.connect();
  const cooldown = () => sleep(rand(...CONFIG.sessionCooldown));

  // ---- 第 1 步:多关键词采集列表(新 securityId + 新职位追加进 jobs_all.json) ----
  const JOBS_FILE = path.join(HERE, 'jobs_all.json');
  const jobsAll = JSON.parse(fs.readFileSync(JOBS_FILE, 'utf8'));
  const knownIds = new Set(jobsAll.map(j => j.encryptJobId));
  done.forEach(id => knownIds.add(id));
  const targets = [];
  for (const f of ['targets_p234.json', 'targets_p567.json']) {
    try { for (const t of JSON.parse(fs.readFileSync(path.join(HERE, f), 'utf8'))) { if (!done.has(t.encryptJobId)) targets.push(t); } } catch (e) {}
  }
  log(`既有待采 ${targets.length} 条;多关键词搜索: ${CONFIG.queries.join(' / ')}`);

  for (const query of CONFIG.queries) {
    let newForQuery = 0;
    for (let page = 1; page <= CONFIG.maxPagesPerQuery; page += CONFIG.listPerSession) {
      const tasks = [];
      for (let p = page; p < Math.min(page + CONFIG.listPerSession, CONFIG.maxPagesPerQuery + 1); p++) tasks.push({ page: p, query });
      let result = null;
      for (let attempt = 0; attempt < 3; attempt++) {
        const s = await newSession();
        try {
          result = await evalInPage(s.pws, LIST_FN(tasks));
        } catch (e) { log(`列表会话异常: ${e.message}`); }
        s.pws.close();
        await browser.send('Target.closeTarget', { targetId: s.targetId }).catch(() => {});
        if (result && !result.error) break;
        if (result && result.error) log(`列表失败(第${attempt + 1}次): ${JSON.stringify(result.error)}`);
        await cooldown();
      }
      if (!result || result.error) { log(`「${query}」page ${tasks.map(t => t.page).join(',')} 跳过(3次失败)`); continue; }
      let lastHasMore = true;
      for (const p of result.pages) {
        lastHasMore = p.hasMore;
        for (const j of p.jobs) {
          if (knownIds.has(j.encryptJobId)) continue;
          knownIds.add(j.encryptJobId);
          jobsAll.push(j);                    // 新职位进数据源(Excel 可见)
          targets.push({ securityId: j.securityId, itemId: j.itemId, encryptJobId: j.encryptJobId, lid: p.lid });
          newForQuery++;
        }
      }
      const first = result.pages[0];
      log(`「${query}」page ${tasks.map(t => t.page).join(',')}: resCount=${first ? first.resCount : '?'} 新增${newForQuery}`);
      if (!lastHasMore) break; // 该词翻完了
      await cooldown();
    }
    log(`「${query}」完成,新增 ${newForQuery} 条;累计已知职位 ${knownIds.size}`);
    fs.writeFileSync(JOBS_FILE, JSON.stringify(jobsAll, null, 1)); // 每个词落盘一次
  }
  log(`详情队列共 ${targets.length} 条(总职位 ${knownIds.size})`);

  // ---- 第 2 步:批量采详情 ----
  let success = 0, err37 = 0;
  const failed17 = new Set();
  for (let i = 0; i < targets.length; i += CONFIG.detailPerSession) {
    const batch = targets.slice(i, i + CONFIG.detailPerSession);
    let result = null;
    for (let attempt = 0; attempt < 3; attempt++) {
      const s = await newSession();
      try {
        result = await evalInPage(s.pws, DETAIL_FN(batch));
      } catch (e) { log(`详情会话异常: ${e.message}`); }
      s.pws.close();
      await browser.send('Target.closeTarget', { targetId: s.targetId }).catch(() => {});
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
  log(`本轮成功 ${success};code17 失效 ${failed17.size} 条;37 触发 ${err37} 次(均换会话恢复)`);
  log(`职位总数 ${knownIds.size},已采详情 ${done.size}`);
  log(`下一步: python export_excel.py`);
  browser.close();
  // Chrome 保留运行;不需要时可任务管理器结束
})().catch((e) => { log('致命错误: ' + e.message); process.exit(1); });
