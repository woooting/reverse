/**
 * BOSS直聘 - 广州爬虫岗位采集脚本(纯协议)
 *
 * 数据流:
 *   1. POST /wapi/zpgeek/search/joblist.json  翻页采集职位列表(含薪资/公司规模/区域)
 *   2. GET  /wapi/zpgeek/job/detail.json      逐条采集 JD/完整地址/经纬度
 *   3. 输出 jobs_data.json,由 export_excel.py 转 Excel
 *
 * 凭证:读 session.json(从浏览器导出的 cookie/UA)。
 *   session.json 不存在时自动从 debug_joblist_req.json 提取生成。
 *   凭证失效(wt2 约10天、__zp_stoken__ 约2.7天)时:用浏览器打开
 *   https://www.zhipin.com/web/geek/job?query=爬虫&city=101280100 正常搜索一次,
 *   重新导出请求替换 session.json 即可,脚本支持断点续采。
 *
 * 风控保护:随机延迟 + 失败熔断 + 断点续采,请勿调小延迟。
 */
const fs = require('fs');
const path = require('path');

// ============ 配置 ============
const CONFIG = {
  city: '101280100',        // 广州
  query: '爬虫',
  pageSize: 15,
  maxPages: 20,             // 220条/15 ≈ 15页,留余量
  listDelay: [4000, 8000],  // 列表页间隔(毫秒,随机区间)
  detailDelay: [3000, 7000],// 详情请求间隔
  timeout: 30000,
  dataFile: path.join(__dirname, 'jobs_data.json'),
  sessionFile: path.join(__dirname, 'session.json'),
  debugReqFile: path.join(__dirname, 'debug_joblist_req.json'),
};

// ============ 工具 ============
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
const rand = (a, b) => a + Math.floor(Math.random() * (b - a));
const randDelay = ([a, b]) => rand(a, b);
const log = (msg) => console.log(`[${new Date().toLocaleTimeString()}] ${msg}`);

function loadSession() {
  if (fs.existsSync(CONFIG.sessionFile)) {
    return JSON.parse(fs.readFileSync(CONFIG.sessionFile, 'utf8'));
  }
  if (fs.existsSync(CONFIG.debugReqFile)) {
    const d = JSON.parse(fs.readFileSync(CONFIG.debugReqFile, 'utf8'));
    const session = {
      cookie: d.requestHeaders.cookie,
      userAgent: d.requestHeaders['user-agent'],
      token: d.requestHeaders.token,
      zp_token: d.requestHeaders['zp_token'],
      referer: 'https://www.zhipin.com/web/geek/jobs?query=%E7%88%AC%E8%99%AB&city=101280100',
      exportedAt: new Date().toISOString(),
    };
    fs.writeFileSync(CONFIG.sessionFile, JSON.stringify(session, null, 2));
    log(`已从 debug_joblist_req.json 提取凭证 -> session.json`);
    return session;
  }
  throw new Error('找不到 session.json / debug_joblist_req.json,请先在浏览器完成一次搜索并导出请求');
}

function buildHeaders(session) {
  return {
    accept: 'application/json, text/plain, */*',
    'content-type': 'application/x-www-form-urlencoded',
    cookie: session.cookie,
    origin: 'https://www.zhipin.com',
    referer: session.referer,
    'user-agent': session.userAgent,
    'x-requested-with': 'XMLHttpRequest',
    traceid: 'F-' + Math.random().toString(36).slice(2, 26),
    ...(session.token ? { token: session.token } : {}),
    ...(session.zp_token ? { zp_token: session.zp_token } : {}),
  };
}

async function safeFetch(url, options) {
  const ctrl = new AbortController();
  const timer = setTimeout(() => ctrl.abort(), CONFIG.timeout);
  try {
    const resp = await fetch(url, { ...options, signal: ctrl.signal });
    const text = await resp.text();
    return { resp, text };
  } finally {
    clearTimeout(timer);
  }
}

// 解析接口返回;返回 {ok, json, hint}
function parseApi(text) {
  try {
    const json = JSON.parse(text);
    if (json && json.code === 0) return { ok: true, json };
    return { ok: false, json, hint: `接口 code=${json && json.code}, message=${json && json.message}` };
  } catch {
    return { ok: false, json: null, hint: `返回非 JSON(疑似安全验证页): ${text.slice(0, 200)}` };
  }
}

// ============ 第一步:采集职位列表 ============
async function crawlList(session, state) {
  const headers = buildHeaders(session);
  let lid = state.lid || '';
  let totalKnown = 0;

  for (let page = state.nextListPage || 1; page <= CONFIG.maxPages; page++) {
    const body = new URLSearchParams({
      page: String(page),
      pageSize: String(CONFIG.pageSize),
      city: CONFIG.city,
      query: CONFIG.query,
      expectInfo: '', multiSubway: '', multiBusinessDistrict: '',
      position: '', jobType: '', salary: '', experience: '',
      degree: '', industry: '', scale: '', stage: '',
      scene: '1', encryptExpectId: '',
    }).toString();

    const url = `https://www.zhipin.com/wapi/zpgeek/search/joblist.json?_=${Date.now()}`;
    log(`列表 第${page}页 请求中...`);
    let parsed;
    try {
      const { resp, text } = await safeFetch(url, { method: 'POST', headers, body });
      if (resp.status !== 200) {
        throw new Error(`HTTP ${resp.status}`);
      }
      parsed = parseApi(text);
    } catch (e) {
      // 单次失败重试一次
      log(`请求异常(${e.message}),5秒后重试一次...`);
      await sleep(5000);
      const { resp, text } = await safeFetch(url, { method: 'POST', headers, body });
      if (resp.status !== 200) throw new Error(`重试仍失败: HTTP ${resp.status}`);
      parsed = parseApi(text);
    }
    if (!parsed.ok) throw new Error(`列表接口异常: ${parsed.hint}`);

    const zd = parsed.json.zpData;
    if (zd.lid) lid = zd.lid;
    if (zd.resCount) totalKnown = zd.resCount;

    const jobs = zd.jobList || [];
    let newCount = 0;
    for (const j of jobs) {
      if (!state.jobs[j.encryptJobId]) {
        state.jobs[j.encryptJobId] = { list: j, detail: null };
        newCount++;
      }
    }
    state.nextListPage = page + 1;
    state.lid = lid;
    log(`列表 第${page}页: ${jobs.length}条(新增${newCount}),累计${Object.keys(state.jobs).length}/${totalKnown},hasMore=${zd.hasMore}`);

    saveState(state);
    if (!zd.hasMore || jobs.length === 0) {
      log('列表采集完成(hasMore=false)');
      break;
    }
    await sleep(randDelay(CONFIG.listDelay));
  }
}

// ============ 第二步:采集职位详情(JD/地址/公司) ============
async function crawlDetails(session, state) {
  const headers = { ...buildHeaders(session) };
  delete headers['content-type']; // GET 请求不需要
  const ids = Object.keys(state.jobs).filter((id) => !state.jobs[id].detail);
  const total = ids.length;
  log(`待采集详情 ${total} 条`);
  let done = 0;

  for (const id of ids) {
    const entry = state.jobs[id];
    const j = entry.list;
    const lidParam = `${state.lid || ''}.search.${j.itemId || 1}`;
    const url = `https://www.zhipin.com/wapi/zpgeek/job/detail.json?securityId=${encodeURIComponent(j.securityId)}&lid=${encodeURIComponent(lidParam)}&_=${Date.now()}`;

    let parsed;
    try {
      const { resp, text } = await safeFetch(url, { method: 'GET', headers });
      if (resp.status !== 200) throw new Error(`HTTP ${resp.status}`);
      parsed = parseApi(text);
    } catch (e) {
      log(`详情异常(${e.message}),5秒后重试一次...`);
      await sleep(5000);
      const { resp, text } = await safeFetch(url, { method: 'GET', headers });
      if (resp.status !== 200) throw new Error(`重试仍失败: HTTP ${resp.status}`);
      parsed = parseApi(text);
    }

    if (parsed.ok) {
      const zd = parsed.json.zpData || {};
      entry.detail = {
        jobInfo: zd.jobInfo || {},
        brandComInfo: zd.brandComInfo || {},
        bossInfo: zd.bossInfo || {},
      };
      done++;
      if (done % 10 === 0 || done === total) {
        log(`详情进度: ${done}/${total}`);
        saveState(state);
      }
    } else {
      // securityId 过期等业务错误:记录并继续(职位可能已下线);安全验证类错误则熔断
      const code = parsed.json && parsed.json.code;
      if (code === 1001 || code === 302 || /安全|验证/.test(String(parsed.json && parsed.json.message))) {
        saveState(state);
        throw new Error(`疑似触发风控(code=${code}): ${parsed.hint}`);
      }
      entry.detail = { error: parsed.hint };
      log(`职位 ${j.jobName} 详情获取失败,已跳过: ${parsed.hint}`);
    }
    await sleep(randDelay(CONFIG.detailDelay));
  }
  saveState(state);
}

// ============ 状态持久化(断点续采) ============
function saveState(state) {
  fs.writeFileSync(CONFIG.dataFile, JSON.stringify(state, null, 1), 'utf8');
}

function loadState() {
  if (fs.existsSync(CONFIG.dataFile)) {
    const s = JSON.parse(fs.readFileSync(CONFIG.dataFile, 'utf8'));
    log(`已加载进度: ${Object.keys(s.jobs).length} 个职位,详情完成 ${Object.values(s.jobs).filter((v) => v.detail).length}`);
    return s;
  }
  return { jobs: {}, nextListPage: 1, lid: '', startedAt: new Date().toISOString() };
}

// ============ 主流程 ============
(async () => {
  const session = loadSession();
  const state = loadState();
  log(`开始采集: 城市=${CONFIG.city} 关键词=${CONFIG.query}`);
  try {
    if (!state.listDone) {
      await crawlList(session, state);
      state.listDone = true;
      saveState(state);
    }
    await crawlDetails(session, state);
    log(`全部完成: 共 ${Object.keys(state.jobs).length} 个职位,输出 ${CONFIG.dataFile}`);
    log('下一步: python export_excel.py 生成 Excel');
  } catch (e) {
    log(`[停止] ${e.message}`);
    log('进度已保存,修复后重新运行本脚本即可断点续采。');
    process.exitCode = 2;
  }
})();
