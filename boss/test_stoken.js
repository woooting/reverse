// 定量实验:新导出的 stoken 连续请求 3 页,观察是否触发 code=37
const fs = require('fs');
const path = require('path');
const session = JSON.parse(fs.readFileSync(path.join(__dirname, 'session.json'), 'utf8'));

const headers = {
  'accept': 'application/json, text/plain, */*',
  'content-type': 'application/x-www-form-urlencoded',
  'cookie': session.cookie,
  'origin': 'https://www.zhipin.com',
  'referer': session.referer,
  'user-agent': session.userAgent,
  'x-requested-with': 'XMLHttpRequest',
  'traceid': 'F-' + Math.random().toString(36).slice(2, 26),
};

async function tryPage(page) {
  const body = new URLSearchParams({
    page: String(page), pageSize: '15', city: '101280100', query: '爬虫',
    expectInfo: '', multiSubway: '', multiBusinessDistrict: '', position: '',
    jobType: '', salary: '', experience: '', degree: '', industry: '',
    scale: '', stage: '', scene: '1', encryptExpectId: '',
  }).toString();
  const url = `https://www.zhipin.com/wapi/zpgeek/search/joblist.json?_=${Date.now()}`;
  const resp = await fetch(url, { method: 'POST', headers, body });
  const text = await resp.text();
  let out;
  try {
    const j = JSON.parse(text);
    out = j.code === 0 ? `code=0, ${j.zpData.jobList.length}条, hasMore=${j.zpData.hasMore}` : `code=${j.code}, ${j.message}`;
  } catch { out = `非JSON: ${text.slice(0, 100)}`; }
  console.log(`page=${page}: HTTP ${resp.status} ${out}`);
  return text;
}

(async () => {
  for (const p of [1, 2, 3]) {
    await tryPage(p);
    if (p < 3) await new Promise(r => setTimeout(r, 5000));
  }
})();
