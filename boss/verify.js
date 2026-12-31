// 验证纯协议请求 joblist 接口的可行性
// 从 debug_joblist_req.json 读取浏览器导出的完整凭证
const fs = require('fs');
const path = require('path');

const debug = JSON.parse(fs.readFileSync(path.join(__dirname, 'debug_joblist_req.json'), 'utf8'));
const H = debug.requestHeaders;

const UA = H['user-agent'];
const COOKIE = H['cookie'];
const TOKEN = H['token'];
const ZP_TOKEN = H['zp_token'];
const REFERER = 'https://www.zhipin.com/web/geek/jobs?query=%E7%88%AC%E8%99%AB&city=101280100';

function buildHeaders({ withToken = true, withZpToken = true } = {}) {
  const h = {
    'accept': 'application/json, text/plain, */*',
    'content-type': 'application/x-www-form-urlencoded',
    'cookie': COOKIE,
    'origin': 'https://www.zhipin.com',
    'referer': REFERER,
    'user-agent': UA,
    'x-requested-with': 'XMLHttpRequest',
    'traceid': 'F-' + Math.random().toString(36).slice(2, 26),
  };
  if (withToken) h['token'] = TOKEN;
  if (withZpToken) h['zp_token'] = ZP_TOKEN;
  return h;
}

function buildBody(page) {
  const params = new URLSearchParams({
    page: String(page),
    pageSize: '15',
    city: '101280100',
    query: '爬虫',
    expectInfo: '',
    multiSubway: '',
    multiBusinessDistrict: '',
    position: '',
    jobType: '',
    salary: '',
    experience: '',
    degree: '',
    industry: '',
    scale: '',
    stage: '',
    scene: '1',
    encryptExpectId: '',
  });
  return params.toString();
}

async function tryFetch(page, opts, label) {
  const url = `https://www.zhipin.com/wapi/zpgeek/search/joblist.json?_=${Date.now()}`;
  try {
    const resp = await fetch(url, {
      method: 'POST',
      headers: buildHeaders(opts),
      body: buildBody(page),
    });
    const text = await resp.text();
    let json;
    try { json = JSON.parse(text); } catch { json = null; }
    if (json && json.code === 0) {
      const list = (json.zpData && json.zpData.jobList) || [];
      console.log(`[${label}] HTTP ${resp.status} code=0 resCount=${json.zpData.resCount} 本页=${list.length}条 首条=${list[0] ? list[0].jobName + ' / ' + list[0].salaryDesc : '-'}`);
    } else {
      console.log(`[${label}] HTTP ${resp.status} 返回异常: ${text.slice(0, 300)}`);
    }
  } catch (e) {
    console.log(`[${label}] 请求失败: ${e.message}`);
  }
}

(async () => {
  await tryFetch(2, {}, '完整头');
  await new Promise(r => setTimeout(r, 4000));
  await tryFetch(2, { withToken: false }, '无token头');
  await new Promise(r => setTimeout(r, 4000));
  await tryFetch(2, { withZpToken: false }, '无zp_token头');
})();
