// 猿人学 question/6（js混淆 回溯）—— 真实 Chrome CDP 采集方案
// 用法: node yuanrenxue/script/yuanrenxue_q6_cdp.js
//
// 为什么用 CDP 而不是纯 requests:
//   m = encodeURIComponent(base64(RSA_PKCS1v15(em, e=32769))) 已完全还原（见 yuanrenxue_q6.py），
//   但 q 是 window.i 累积链 "1-t1|1-t2|..."，服务端会用 q 与该 sessionid 的真实请求历史做回溯比对；
//   纯协议自造的链对不上历史 -> {"0.0":"风控不通过，别匆忙，放慢速度"}。
//   让真实 Chrome 打开题目页面、由页面自己的 JS 生成 window.i/window.o/r(t,o) 请求，
//   再通过 CDP 注入 cookie、点击翻页、读 #pgxList 上的数字最稳。
//   实测（2026-12-18）5 页全部成功；第 5 页 UA 切换为 yuanrenxue；页间隔 ~4.5s。
//
// 抓到的 5 页数字:
//   p1 743329 875245 161960 545650 128934 733715 661557 357491 112176 451898
//   p2 569576 879084 387328 912642 865451 292615 348664 974856 979231 968110
//   p3 777012 194895 590236 546964 930267 933128 195020 734487 384316 801197
//   p4 341315 403111 882296 449226 701282 302416 588027 827540 967022 733807
//   p5 470147 290844 194187 584427 157133 124438 788091 568604 747588 917276
//   加和 = 29075811
//
// 用真实 Chrome (headless) + CDP 注入 cookie 打开题 6 页面，
// 让页面自己的 JS 发请求（window.i 链、window.o、r(t,window.o) 全由页面执行），
// 逐页点击翻页并收集 5 页数字。
const { spawn } = require('child_process');
const os = require('os');
const path = require('path');

const CHROME = 'C:/Program Files/Google/Chrome/Application/chrome.exe';
const PORT = 9333;
const UA_PC = 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/159.0.0.0 Safari/537.36';
const UA_LAST = 'yuanrenxue';
const PAGE_URL = 'https://match.yuanrenxue.cn/match/6';
const COOKIES = [
  ['Hm_lvt_434c501fe98c1a8ec74b813751d4e3e3', '1796635391'],
  ['sessionid', 'yzeq23pri62o605q4v2d9sk8b6n76rb1'],
  ['Hm_lvt_f80b2b389f44bbfb3bfe1704817d44e0', '1796691304,1796954701,1797391176,1797556153'],
  ['HMACCOUNT', 'E881707DA9D81FF3'],
  ['Hm_lpvt_f80b2b389f44bbfb3bfe1704817d44e0', '1797558792'],
];
const sleep = ms => new Promise(r => setTimeout(r, ms));

async function main() {
  const profile = path.join(os.tmpdir(), 'yrx6_cdp_' + Date.now());
  const chrome = spawn(CHROME, [
    '--headless=new', '--disable-gpu', '--no-sandbox', '--disable-dev-shm-usage',
    '--remote-debugging-port=' + PORT, '--user-data-dir=' + profile,
    '--window-size=1280,900', '--no-first-run', '--no-default-browser-check',
    'about:blank'
  ], { stdio: 'ignore' });

  try {
    let target = null;
    for (let i = 0; i < 50; i++) {
      await sleep(200);
      try {
        const list = await (await fetch(`http://127.0.0.1:${PORT}/json/list`)).json();
        target = list.find(t => t.type === 'page');
        if (target) break;
      } catch (e) {}
    }
    if (!target) throw new Error('no devtools target');

    const ws = new WebSocket(target.webSocketDebuggerUrl);
    await new Promise((res, rej) => { ws.onopen = res; ws.onerror = rej; });

    let msgId = 0;
    const pending = new Map();
    ws.onmessage = (ev) => {
      const m = JSON.parse(ev.data);
      if (m.id && pending.has(m.id)) {
        const { resolve, reject } = pending.get(m.id);
        pending.delete(m.id);
        if (m.error) reject(new Error(JSON.stringify(m.error)));
        else resolve(m.result);
      } else if (m.method === 'Network.requestWillBeSent') {
        const url = m.params.request.url;
        if (url.includes('/api/question/6')) {
          console.log('[REQ]', decodeURIComponent(url).slice(0, 420));
        }
      } else if (m.method === 'Page.javascriptDialogOpening') {
        console.log('[DIALOG]', m.params.message);
        send('Page.handleJavaScriptDialog', { accept: true }).catch(() => {});
      }
    };
    const send = (method, params = {}) => new Promise((resolve, reject) => {
      const id = ++msgId;
      pending.set(id, { resolve, reject });
      ws.send(JSON.stringify({ id, method, params }));
    });

    await send('Page.enable');
    await send('Network.enable');
    await send('Runtime.enable');
    const setUA = (ua) => send('Network.setUserAgentOverride', { userAgent: ua, acceptLanguage: 'zh-CN,zh;q=0.9', platform: 'Win32' });
    await setUA(UA_PC);
    for (const [name, value] of COOKIES) {
      await send('Network.setCookie', { name, value, domain: 'match.yuanrenxue.cn', path: '/' });
    }

    const evalJs = async (expr) => {
      const r = await send('Runtime.evaluate', { expression: expr, returnByValue: true, awaitPromise: true });
      if (r.exceptionDetails) throw new Error(JSON.stringify(r.exceptionDetails).slice(0, 300));
      return r.result.value;
    };
    const readNums = () => evalJs("[...document.querySelectorAll('#pgxList .pgx-num')].map(e=>e.textContent.trim())");
    const readStatus = () => evalJs("(document.querySelector('#pgxStatus')||{}).textContent||''");
    const isNumeric = arr => Array.isArray(arr) && arr.length > 0 && arr.every(x => /^\d+$/.test(x));

    await send('Page.navigate', { url: PAGE_URL });
    console.log('navigated, waiting for auto req(1)...');

    const allPages = {};
    // 第 1 页（页面加载自动请求） + 后续点击翻页
    for (let page = 1; page <= 5; page++) {
      if (page > 1) {
        if (page === 5) {          // 第 5 页 UA 切 yuanrenxue
          await setUA(UA_LAST);
          console.log('UA switched to yuanrenxue for page 5');
        }
        const sel = `.pgx-page[data-page='${page}']`;
        const clicked = await evalJs(`(function(){var e=document.querySelector("${sel}"); if(e){e.click(); return true;} return false;})()`);
        console.log('click page', page, 'ok=', clicked);
      }
      let nums = null;
      for (let t = 0; t < 15; t++) {
        await sleep(1000);
        const status = await readStatus();
        nums = await readNums();
        if (isNumeric(nums)) break;
        if (t === 14) console.log('page', page, 'no data; status=', status, 'nums=', nums);
      }
      console.log(`PAGE ${page}:`, JSON.stringify(nums), 'status=', await readStatus());
      if (isNumeric(nums)) allPages[page] = nums.map(Number);
      await sleep(4000);   // 页间间隔
    }

    const flat = Object.values(allPages).flat();
    console.log('ALL:', JSON.stringify(allPages));
    console.log('SUM=', flat.reduce((a, b) => a + b, 0), 'count=', flat.length);
  } finally {
    chrome.kill();
  }
}
main().catch(e => { console.error('ERR', e); process.exit(1); });
