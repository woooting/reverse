/**
 * 实验 F:Node vm 补环境执行 security-js 生成 __zp_stoken__(用户要的补环境方案)
 *
 * 闭环:
 *   1. 浏览器(9223,CDP)导航一次 + 60ms 轮询抢截 SSR seed(浏览器的全部参与就这么几秒)
 *   2. Node vm.createContext 补浏览器环境(window/document/navigator/... stub)
 *   3. 在 vm 里执行 security-js 原文 -> 取 ABC -> new ABC().z(seed, tsAdj) 生成 token
 *   4. node fetch wapi(替换 cookie 的 __zp_stoken__)-> code=0 = 补环境成功
 *
 * 参考:实验A证明 页面iframe内 z(SSR seed) 的 token 有效;z 在 about:blank iframe
 * (极简环境)可执行 -> Node stub 不需要真实 DOM,给一个"像浏览器"的通用环境即可。
 */
const fs = require('fs');
const path = require('path');
const vm = require('vm');

const HERE = __dirname;
const sleep = (ms) => new Promise(r => setTimeout(r, ms));

// ---------------- CDP(只用于抢 seed) ----------------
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
  pws.close();
  await bws.send('Target.closeTarget', { targetId }).catch(() => {});
  bws.close();
  return { seed, sname, sts };
}

// ---------------- 补环境 sandbox ----------------
function createSandbox(ua) {
  const sandbox = {};
  sandbox.globalThis = sandbox;
  sandbox.window = sandbox;
  sandbox.self = sandbox;
  sandbox.top = sandbox;
  sandbox.parent = sandbox;
  // document(about:blank iframe 语义)
  sandbox.document = {
    cookie: '',
    referrer: 'https://www.zhipin.com/',
    title: '',
    domain: 'www.zhipin.com',
    URL: 'about:blank',
    documentURI: 'about:blank',
    compatMode: 'CSS1Compat',
    characterSet: 'UTF-8',
    readyState: 'complete',
    hidden: false,
    visibilityState: 'visible',
    createElement: (tag) => ({ tagName: tag, style: {}, children: [], setAttribute() {}, getAttribute() { return null; }, appendChild() {}, removeChild() {}, addEventListener() {}, removeEventListener() {}, attachEvent() {}, getElementsByTagName: () => [], innerHTML: '', textContent: '' }),
    createTextNode: () => ({ textContent: '' }),
    getElementsByTagName: () => [],
    getElementById: () => null,
    getElementsByClassName: () => [],
    querySelector: () => null,
    querySelectorAll: () => [],
    addEventListener: () => {},
    removeEventListener: () => {},
    createEvent: () => ({ initEvent() {} }),
    documentElement: { style: {}, clientWidth: 1536, clientHeight: 776, getElementsByTagName: () => [] },
    body: { appendChild() {}, removeChild() {}, style: {} },
    head: { appendChild() {}, removeChild() {} },
  };
  // navigator
  sandbox.navigator = {
    userAgent: ua,
    appVersion: '5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/159.0.0.0 Safari/537.36',
    appName: 'Netscape',
    appCodeName: 'Mozilla',
    vendor: 'Google Inc.',
    product: 'Gecko',
    productSub: '20030107',
    platform: 'Win32',
    oscpu: undefined,
    language: 'zh-CN',
    languages: ['zh-CN', 'zh'],
    webdriver: false,
    cookieEnabled: true,
    onLine: true,
    doNotTrack: null,
    hardwareConcurrency: 8,
    deviceMemory: 8,
    maxTouchPoints: 0,
    plugins: { length: 5, item: () => null, namedItem: () => null, refresh() {}, [Symbol.iterator]: function* () {} },
    mimeTypes: { length: 2, item: () => null, namedItem: () => null, [Symbol.iterator]: function* () {} },
    javaEnabled: () => false,
    sendBeacon: () => true,
  };
  // location(about:blank)
  sandbox.location = {
    href: 'about:blank', protocol: 'about:', host: '', hostname: '', port: '', pathname: 'blank',
    search: '', hash: '', origin: 'null', ancestorOrigins: {},
    toString: () => 'about:blank', assign() {}, replace() {}, reload() {},
  };
  sandbox.screen = { width: 1536, height: 776, availWidth: 1536, availHeight: 728, colorDepth: 24, pixelDepth: 24, availLeft: 0, availTop: 0, orientation: { type: 'landscape-primary' } };
  sandbox.history = { length: 1, scrollRestoration: 'auto', state: null, pushState() {}, replaceState() {}, back() {}, forward() {}, go() {} };
  sandbox.performance = {
    now: () => Date.now(),
    timeOrigin: Date.now(),
    timing: { navigationStart: Date.now() },
    navigation: { type: 0, redirectCount: 0 },
    getEntries: () => [], getEntriesByType: () => [], getEntriesByName: () => [], mark() {}, measure() {},
  };
  sandbox.localStorage = { length: 0, getItem: () => null, setItem() {}, removeItem() {}, clear() {}, key: () => null };
  sandbox.sessionStorage = { length: 0, getItem: () => null, setItem() {}, removeItem() {}, clear() {}, key: () => null };
  // timers / events
  sandbox.setTimeout = setTimeout; sandbox.clearTimeout = clearTimeout;
  sandbox.setInterval = setInterval; sandbox.clearInterval = clearInterval;
  sandbox.requestAnimationFrame = (cb) => setTimeout(cb, 16);
  sandbox.cancelAnimationFrame = clearTimeout;
  sandbox.addEventListener = () => {}; sandbox.removeEventListener = () => {};
  sandbox.dispatchEvent = () => true;
  sandbox.postMessage = () => {};
  sandbox.alert = () => {}; sandbox.confirm = () => true; sandbox.prompt = () => null;
  sandbox.open = () => null; sandbox.close = () => {};
  sandbox.focus = () => {}; sandbox.blur = () => {};
  sandbox.getComputedStyle = () => ({ getPropertyValue: () => '' });
  sandbox.matchMedia = () => ({ matches: false, media: '', addEventListener() {}, addListener() {} });
  sandbox.customElements = { define() {}, get() { return undefined; }, whenDefined: () => Promise.resolve() };
  sandbox.MutationObserver = class { observe() {} disconnect() {} takeRecords() { return []; } };
  sandbox.IntersectionObserver = class { observe() {} disconnect() {} unobserve() {} };
  sandbox.ResizeObserver = class { observe() {} disconnect() {} unobserve() {} };
  sandbox.PerformanceObserver = class { observe() {} disconnect() {} takeRecords() { return []; } };
  // console(静音,防 console 反调试)
  sandbox.console = { log() {}, warn() {}, error() {}, info() {}, debug() {}, table() {}, trace() {}, dir() {}, count() {}, group() {}, groupEnd() {}, time() {}, timeEnd() {} };
  // 编码/base64
  sandbox.atob = (s) => Buffer.from(String(s), 'base64').toString('binary');
  sandbox.btoa = (s) => Buffer.from(String(s), 'binary').toString('base64');
  sandbox.TextEncoder = TextEncoder;
  sandbox.TextDecoder = TextDecoder;
  sandbox.escape = escape; sandbox.unescape = unescape;
  sandbox.encodeURIComponent = encodeURIComponent;
  sandbox.decodeURIComponent = decodeURIComponent;
  sandbox.encodeURI = encodeURI; sandbox.decodeURI = decodeURI;
  return sandbox;
}

// ---------------- 主流程 ----------------
async function main() {
  const session = JSON.parse(fs.readFileSync(path.join(HERE, 'session.json'), 'utf8'));
  const UA = session.userAgent;
  const jsPath = path.join(HERE, 'env_materials', 'security_js_9deaa428.js');
  const securityCode = fs.readFileSync(jsPath, 'utf8');

  console.log('== 步骤1: 浏览器抢截 SSR seed ==');
  const { seed, sname, sts } = await grabSSRSeed();
  if (!seed || !sts || !sname) { console.log('!! 抢 seed 失败'); process.exit(1); }
  console.log('seed:', seed.slice(0, 20) + '... | sname:', sname, '| sts:', sts);

  console.log('== 步骤2: Node vm 补环境执行 security-js ==');
  const sandbox = createSandbox(UA);
  const ctx = vm.createContext(sandbox);
  let abcFound = null;
  try {
    vm.runInContext(securityCode, ctx, { timeout: 15000 });
  } catch (e) {
    console.log('执行异常(可能无害,继续找 ABC):', e.message.slice(0, 150));
  }
  abcFound = sandbox.ABC || (sandbox.window && sandbox.window.ABC);
  console.log('ABC 类型:', typeof abcFound);
  if (typeof abcFound !== 'function') {
    console.log('!! security-js 未挂 ABC(环境检测失败或挂载点不同)');
    console.log('sandbox 键:', Object.keys(sandbox).slice(0, 40).join(','));
    process.exit(1);
  }

  console.log('== 步骤3: vm 内调 z(seed, tsAdj) ==');
  const tsAdj = parseInt(sts) + (480 + new Date().getTimezoneOffset()) * 60000;
  let token = null;
  try {
    const zCall = `String(new ABC().z(${JSON.stringify(seed)}, ${JSON.stringify(tsAdj)}))`;
    token = vm.runInContext(zCall, ctx, { timeout: 10000 });
  } catch (e) {
    console.log('!! z() 调用异常:', e.message.slice(0, 200));
    process.exit(1);
  }
  console.log('token len:', token ? token.length : 0, '| 前50:', token ? token.slice(0, 50) : null);
  if (!token || token.length < 50) { console.log('!! token 异常'); process.exit(1); }

  console.log('== 步骤4: 纯协议验证(node fetch wapi) ==');
  const newCookie = session.cookie.replace(/__zp_stoken__=[^;]*/, '__zp_stoken__=' + encodeURIComponent(token));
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

  console.log('===== 判决 =====');
  if (json && json.code === 0) {
    console.log('>>> 补环境成功!Node vm 生成的 token 通过服务端校验!');
    console.log('    闭环:浏览器(数秒,抢seed) -> Node vm(security-js 原文执行) -> 纯协议请求');
    fs.writeFileSync(path.join(HERE, 'env_materials', 'vm_token_ok.json'), JSON.stringify({ seed, sname, sts, tsAdj, token, ok: true }, null, 2));
  } else {
    console.log('>>> token 被拒。下一步:打桩对比 vm 环境与页面 iframe 环境的访问差异');
  }
}
main().catch(e => { console.log('错误:', e.message); process.exit(1); });
