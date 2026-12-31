/**
 * 实验 G:打桩记录 z() 的环境访问(vm Proxy 记录),找出 stub 与真实 iframe 的差异
 * 输出:security-js 执行期访问 vs z() 调用期访问(按频次排序)
 */
const fs = require('fs');
const path = require('path');
const vm = require('vm');

const HERE = __dirname;
const sleep = (ms) => new Promise(r => setTimeout(r, ms));

class WS {
  constructor(url) { this.url = url; this.id = 0; this.pending = new Map(); }
  connect() {
    return new Promise((res, rej) => {
      this.ws = new WebSocket(this.url);
      this.ws.onopen = () => res();
      this.ws.onerror = () => rej(new Error('WS失败'));
      this.ws.onmessage = (ev) => {
        const m = JSON.parse(ev.data);
        if (m.id && this.pending.has(m.id)) {
          const p = this.pending.get(m.id); this.pending.delete(m.id);
          m.error ? p.rej(new Error(m.error.message)) : p.res(m.result);
        }
      };
    });
  }
  send(method, params = {}) {
    const id = ++this.id;
    this.ws.send(JSON.stringify({ id, method, params }));
    return new Promise((res, rej) => {
      this.pending.set(id, { res, rej });
      setTimeout(() => { if (this.pending.has(id)) { this.pending.delete(id); rej(new Error('timeout ' + method)); } }, 30000);
    });
  }
  close() { try { this.ws.close(); } catch (e) {} }
}

async function grabSSRSeed() {
  const ver = await (await fetch('http://127.0.0.1:9223/json/version')).json();
  const bws = new WS(ver.webSocketDebuggerUrl);
  await bws.connect();
  const { targetId } = await bws.send('Target.createTarget', { url: 'about:blank' });
  let pageWsUrl = null;
  for (let i = 0; i < 20; i++) {
    const list = await (await fetch('http://127.0.0.1:9223/json/list')).json();
    const hit = list.find(p => p.id === targetId);
    if (hit) { pageWsUrl = hit.webSocketDebuggerUrl; break; }
    await sleep(400);
  }
  const pws = new WS(pageWsUrl);
  await pws.connect();
  await pws.send('Page.navigate', { url: 'https://www.zhipin.com/web/geek/job?query=%E7%88%AC%E8%99%AB&city=101280100' });
  let seed = null, sname = null, sts = null;
  for (let i = 0; i < 150; i++) {
    try {
      const r = await pws.send('Runtime.evaluate', { expression: 'document.cookie', returnByValue: true });
      const c = String(r.result && r.result.value || '');
      if (!seed) {
        const m = c.match(/(?:^|;\s*)__zp_sseed__=([^;]*)/);
        if (m) { seed = m[1]; sname = (c.match(/(?:^|;\s*)__zp_sname__=([^;]*)/) || [])[1]; sts = (c.match(/(?:^|;\s*)__zp_sts__=([^;]*)/) || [])[1]; }
      } else if (!/(?:^|;\s*)__zp_sseed__=/.test(c)) break;
    } catch (e) {}
    await sleep(60);
  }
  // 顺便抓页面的 document.cookie(真实 iframe 能看到的,vm 也给这个)
  const rc = await pws.send('Runtime.evaluate', { expression: 'document.cookie', returnByValue: true });
  const realCookie = String(rc.result && rc.result.value || '');
  pws.close();
  await bws.send('Target.closeTarget', { targetId }).catch(() => {});
  bws.close();
  return { seed, sname, sts, realCookie };
}

function createSandbox(ua, realCookie, accessLog) {
  const sandbox = {};
  sandbox.globalThis = sandbox;
  sandbox.window = sandbox;
  sandbox.self = sandbox;
  sandbox.top = sandbox;
  sandbox.parent = sandbox;

  const proxyGet = (name, target) => new Proxy(target, {
    get(t, k) {
      if (typeof k === 'string') accessLog.push(name + '.' + k);
      const v = t[k];
      return typeof v === 'function' ? v.bind(t) : v;
    },
  });

  // document: cookie 用真实页面的!其余 stub
  const docBase = {
    cookie: realCookie,
    referrer: 'https://www.zhipin.com/',
    title: '',
    domain: 'www.zhipin.com',
    URL: 'about:blank',
    readyState: 'complete',
    hidden: false,
    visibilityState: 'visible',
    createElement: (tag) => ({ tagName: tag, style: {}, setAttribute() {}, getAttribute() { return null; }, appendChild() {}, removeChild() {}, addEventListener() {}, removeEventListener() {}, getElementsByTagName: () => [] }),
    getElementsByTagName: () => [],
    getElementById: () => null,
    getElementsByClassName: () => [],
    querySelector: () => null,
    querySelectorAll: () => [],
    addEventListener: () => {},
    removeEventListener: () => {},
    createEvent: () => ({ initEvent() {} }),
    documentElement: { style: {}, clientWidth: 1536, clientHeight: 776 },
    body: { appendChild() {}, removeChild() {}, style: {} },
    head: { appendChild() {}, removeChild() {} },
  };
  sandbox.document = proxyGet('document', docBase);

  const navBase = {
    userAgent: ua,
    appVersion: '5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/159.0.0.0 Safari/537.36',
    appName: 'Netscape', appCodeName: 'Mozilla',
    vendor: 'Google Inc.', product: 'Gecko', productSub: '20030107',
    platform: 'Win32',
    language: 'zh-CN', languages: ['zh-CN', 'zh'],
    webdriver: false, cookieEnabled: true, onLine: true, doNotTrack: null,
    hardwareConcurrency: 8, deviceMemory: 8, maxTouchPoints: 0,
    plugins: { length: 5, item: () => null, namedItem: () => null, refresh() {} },
    mimeTypes: { length: 2, item: () => null, namedItem: () => null },
    javaEnabled: () => false, sendBeacon: () => true,
  };
  sandbox.navigator = proxyGet('navigator', navBase);

  const locBase = {
    href: 'about:blank', protocol: 'about:', host: '', hostname: '', port: '', pathname: 'blank',
    search: '', hash: '', origin: 'null',
    toString: () => 'about:blank', assign() {}, replace() {}, reload() {},
  };
  sandbox.location = proxyGet('location', locBase);

  const screenBase = { width: 1536, height: 776, availWidth: 1536, availHeight: 728, colorDepth: 24, pixelDepth: 24 };
  sandbox.screen = proxyGet('screen', screenBase);

  sandbox.history = { length: 1, pushState() {}, replaceState() {} };
  sandbox.performance = { now: () => Date.now(), timeOrigin: Date.now(), timing: { navigationStart: Date.now() }, getEntries: () => [] };
  sandbox.localStorage = { length: 0, getItem: () => null, setItem() {}, removeItem() {}, key: () => null };
  sandbox.sessionStorage = { length: 0, getItem: () => null, setItem() {}, removeItem() {}, key: () => null };
  sandbox.setTimeout = setTimeout; sandbox.clearTimeout = clearTimeout;
  sandbox.setInterval = setInterval; sandbox.clearInterval = clearInterval;
  sandbox.requestAnimationFrame = (cb) => setTimeout(cb, 16);
  sandbox.addEventListener = () => {}; sandbox.removeEventListener = () => {};
  sandbox.alert = () => {}; sandbox.confirm = () => true; sandbox.prompt = () => null;
  sandbox.matchMedia = () => ({ matches: false, media: '', addEventListener() {} });
  sandbox.getComputedStyle = () => ({ getPropertyValue: () => '' });
  sandbox.MutationObserver = class { observe() {} disconnect() {} };
  sandbox.console = { log() {}, warn() {}, error() {}, info() {}, debug() {}, trace() {} };
  sandbox.atob = (s) => Buffer.from(String(s), 'base64').toString('binary');
  sandbox.btoa = (s) => Buffer.from(String(s), 'binary').toString('base64');
  sandbox.TextEncoder = TextEncoder; sandbox.TextDecoder = TextDecoder;
  return sandbox;
}

function summarize(arr) {
  const map = new Map();
  for (const a of arr) map.set(a, (map.get(a) || 0) + 1);
  return [...map.entries()].sort((a, b) => b[1] - a[1]).map(([k, c]) => `${k} x${c}`).join('\n');
}

async function main() {
  const session = JSON.parse(fs.readFileSync(path.join(HERE, 'session.json'), 'utf8'));
  const UA = session.userAgent;
  const securityCode = fs.readFileSync(path.join(HERE, 'env_materials', 'security_js_9deaa428.js'), 'utf8');

  console.log('== 抢 SSR seed + 页面真实 cookie ==');
  const { seed, sname, sts, realCookie } = await grabSSRSeed();
  if (!seed) { console.log('!! 抢 seed 失败'); process.exit(1); }
  console.log('seed ok | 页面 cookie 数:', realCookie ? realCookie.split(';').length : 0);

  const accessLog = [];
  const sandbox = createSandbox(UA, realCookie, accessLog);
  const ctx = vm.createContext(sandbox);

  console.log('== 执行 security-js(记录执行期访问)==');
  const mark1 = accessLog.length;
  try { vm.runInContext(securityCode, ctx, { timeout: 15000 }); } catch (e) { console.log('执行异常(继续):', e.message.slice(0, 100)); }
  const execPhase = accessLog.slice(mark1);
  console.log('执行期访问(' + execPhase.length + ' 条):\n' + summarize(execPhase).slice(0, 800));

  console.log('\n== z() 调用(记录调用期访问)==');
  const tsAdj = parseInt(sts) + (480 + new Date().getTimezoneOffset()) * 60000;
  const mark2 = accessLog.length;
  let token = null;
  try {
    token = vm.runInContext(`String(new ABC().z(${JSON.stringify(seed)}, ${JSON.stringify(tsAdj)}))`, ctx, { timeout: 10000 });
  } catch (e) { console.log('!! z 异常:', e.message.slice(0, 150)); process.exit(1); }
  const zPhase = accessLog.slice(mark2);
  console.log('z() 期访问(' + zPhase.length + ' 条):\n' + summarize(zPhase).slice(0, 800));
  console.log('\ntoken len:', token ? token.length : 0);

  console.log('\n== 验证(合并 cookie:HttpOnly 从 session 补 + 新 token) ==');
  const mergeCookie = (parts, newToken) => {
    const map = {};
    for (const src of parts) {
      for (const p of src.split(';')) {
        const i = p.indexOf('=');
        if (i > 0) map[p.slice(0, i).trim()] = p.slice(i + 1).trim();
      }
    }
    if (newToken) map['__zp_stoken__'] = encodeURIComponent(newToken);
    return Object.entries(map).map(([k, v]) => k + '=' + v).join('; ');
  };
  const newCookie = mergeCookie([session.cookie, realCookie], token);
  const body = new URLSearchParams({ page: '2', pageSize: '15', city: '101280100', query: '爬虫', expectInfo: '', multiSubway: '', multiBusinessDistrict: '', position: '', jobType: '', salary: '', experience: '', degree: '', industry: '', scale: '', stage: '', scene: '1', encryptExpectId: '' }).toString();
  const resp = await fetch('https://www.zhipin.com/wapi/zpgeek/search/joblist.json?_=' + Date.now(), {
    method: 'POST',
    headers: {
      'accept': 'application/json, text/plain, */*',
      'content-type': 'application/x-www-form-urlencoded',
      'cookie': newCookie,
      'origin': 'https://www.zhipin.com',
      'referer': 'https://www.zhipin.com/web/geek/jobs?query=%E7%88%AC%E8%99%AB&city=101280100',
      'user-agent': UA,
      'x-requested-with': 'XMLHttpRequest',
      'token': session.token,
      'zp_token': session.zp_token,
      'traceid': 'F-' + Math.random().toString(36).slice(2, 26),
    },
    body,
  });
  const json = await resp.json().catch(() => null);
  console.log('HTTP:', resp.status, '| code:', json && json.code, '| msg:', json && json.message, '| n:', json && json.zpData && json.zpData.jobList ? json.zpData.jobList.length : 0);
  if (json && json.code === 0) console.log('>>> 补环境成功!(document.cookie 补上真实值后通过)');
  else console.log('>>> 仍被拒,按上面访问清单逐项对照真实 iframe 补齐');
}
main().catch(e => { console.log('错误:', e.message); process.exit(1); });
