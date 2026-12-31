/**
 * 实验 H:从真实浏览器采集环境真值 -> 填进 vm stub -> 重验证
 *   采集:plugins/mimeTypes/screen/hardwareConcurrency/deviceMemory/languages
 *   (z() 的打桩清单里能精确采集的部分;DOM 部分下一步攻)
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

async function collectFromBrowser() {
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
  // 等加载
  for (let i = 0; i < 40; i++) {
    try { const r = await pws.send('Runtime.evaluate', { expression: 'document.readyState', returnByValue: true }); if (r.result && r.result.value === 'complete') break; } catch (e) {}
    await sleep(500);
  }
  for (let i = 0; i < 25; i++) {
    try { const r = await pws.send('Runtime.evaluate', { expression: 'location.href', returnByValue: true }); if (r.result && String(r.result.value).includes('/web/geek/jobs')) break; } catch (e) {}
    await sleep(700);
  }
  await sleep(3000);

  // 采集环境真值 + 抢 seed(导航后的新 seed)分开:先采集(此时 h 可能已消费 seed,重新导航再抢)
  const collectSrc = `JSON.stringify({
    plugins: Array.from(navigator.plugins).map(p => ({ name: p.name, filename: p.filename, description: p.description, length: p.length })),
    mimeTypes: Array.from(navigator.mimeTypes).map(m => ({ type: m.type, suffixes: m.suffixes, description: m.description })),
    screen: { width: screen.width, height: screen.height, availWidth: screen.availWidth, availHeight: screen.availHeight, colorDepth: screen.colorDepth, pixelDepth: screen.pixelDepth },
    hc: navigator.hardwareConcurrency, dm: navigator.deviceMemory,
    languages: navigator.languages,
    ua: navigator.userAgent,
    cookie: document.cookie,
    devicePixelRatio: window.devicePixelRatio,
    innerWidth: window.innerWidth, innerHeight: window.innerHeight,
    outerWidth: window.outerWidth, outerHeight: window.outerHeight,
  })`;
  const rc = await pws.send('Runtime.evaluate', { expression: collectSrc, returnByValue: true, awaitPromise: true });
  const env = JSON.parse(rc.result.value);

  // 重新导航抢 seed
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
  const rc2 = await pws.send('Runtime.evaluate', { expression: 'document.cookie', returnByValue: true });
  env.cookie = String(rc2.result && rc2.result.value || env.cookie);
  pws.close();
  await bws.send('Target.closeTarget', { targetId }).catch(() => {});
  bws.close();
  return { env, seed, sname, sts };
}

function createSandbox(env) {
  const sandbox = {};
  sandbox.globalThis = sandbox;
  sandbox.window = sandbox;
  sandbox.self = sandbox;
  sandbox.top = sandbox;
  sandbox.parent = sandbox;
  // ---- window 级关键属性(实验A的成功环境有而 vm 一直缺的) ----
  sandbox.name = 'zhipinFrame';            // h() 的 iframe name,z 可能以此验证执行容器
  sandbox.origin = 'null';                  // about:blank 的 origin
  sandbox.length = 0;                       // iframe 数量
  sandbox.closed = false;
  sandbox.status = '';
  sandbox.frames = sandbox;
  sandbox.devicePixelRatio = env.devicePixelRatio || 1.25;
  sandbox.innerWidth = env.innerWidth || 1536;
  sandbox.innerHeight = env.innerHeight || 776;
  sandbox.outerWidth = env.outerWidth || 1536;
  sandbox.outerHeight = env.outerHeight || 824;
  sandbox.pageXOffset = 0; sandbox.pageYOffset = 0;
  sandbox.scrollX = 0; sandbox.scrollY = 0;
  sandbox.screenX = 0; sandbox.screenY = 0;
  sandbox.isSecureContext = true;
  // Chrome 特有对象(检测真 Chrome 的重要标志)
  sandbox.chrome = {
    app: { isInstalled: false, getDetails: () => null, getIsInstalled: () => false, installState: () => 'disabled' },
    runtime: { OnInstalledReason: {}, PlatformArch: {}, PlatformNaclArch: {}, PlatformOs: {}, RequestUpdateCheckStatus: {}, connect: () => undefined, sendMessage: () => undefined, id: undefined },
    csi: () => ({}), loadTimes: () => ({ requestTime: Date.now() / 1000, startLoadTime: Date.now() / 1000, commitLoadTime: Date.now() / 1000, finishDocumentLoadTime: Date.now() / 1000, finishLoadTime: Date.now() / 1000, firstPaintTime: Date.now() / 1000, firstPaintAfterLoadTime: 0, navigationType: 'Other', wasFetchedViaSpdy: false, wasNpnNegotiated: true, wasAlternateProtocolAvailable: false, connectionInfo: 'h2' }),
  };

  // ---- 真值填充 ----
  const plugins = env.plugins.map(p => {
    const obj = { name: p.name, filename: p.filename, description: p.description, length: p.length };
    return obj;
  });
  plugins.item = (i) => plugins[i] || null;
  plugins.namedItem = () => null;
  plugins.refresh = () => {};
  plugins[Symbol.iterator] = function* () { for (const p of env.plugins) yield p; };

  const mimeTypes = env.mimeTypes.map(m => ({ type: m.type, suffixes: m.suffixes, description: m.description }));
  mimeTypes.item = (i) => mimeTypes[i] || null;
  mimeTypes.namedItem = () => null;
  mimeTypes[Symbol.iterator] = function* () { for (const m of env.mimeTypes) yield m; };

  sandbox.document = {
    cookie: env.cookie,
    referrer: 'https://www.zhipin.com/',
    title: '', domain: 'www.zhipin.com', URL: 'about:blank',
    readyState: 'complete', hidden: false, visibilityState: 'visible',
    createElement: (tag) => ({
      tagName: tag.toUpperCase(), style: { cssText: '' },
      setAttribute() {}, getAttribute() { return null; },
      appendChild(c) { return c; }, removeChild() {},
      addEventListener() {}, removeEventListener() {},
      getElementsByTagName: () => [], innerHTML: '', textContent: '',
      clientWidth: 0, clientHeight: 0, offsetWidth: 0, offsetHeight: 0,
    }),
    getElementsByTagName: () => [], getElementById: () => null,
    querySelector: () => null, querySelectorAll: () => [],
    addEventListener: () => {}, removeEventListener: () => {},
    documentElement: { style: {}, clientWidth: env.screen.width, clientHeight: env.screen.height },
    body: { appendChild(c) { return c; }, removeChild() {}, style: {}, innerHTML: '', textContent: '' },
    head: { appendChild() {}, removeChild() {} },
  };
  sandbox.navigator = {
    userAgent: env.ua,
    appVersion: '5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/159.0.0.0 Safari/537.36',
    appName: 'Netscape', appCodeName: 'Mozilla', vendor: 'Google Inc.',
    product: 'Gecko', productSub: '20030107', platform: 'Win32',
    language: env.languages[0] || 'zh-CN', languages: env.languages,
    webdriver: false, cookieEnabled: true, onLine: true,
    hardwareConcurrency: env.hc, deviceMemory: env.dm, maxTouchPoints: 0,
    plugins, mimeTypes,
    javaEnabled: () => false, sendBeacon: () => true,
  };
  sandbox.location = {
    href: 'about:blank', protocol: 'about:', host: '', hostname: '', port: '', pathname: 'blank',
    search: '', hash: '', origin: 'null',
    toString: () => 'about:blank', assign() {}, replace() {}, reload() {},
  };
  sandbox.screen = { ...env.screen };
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

async function main() {
  const session = JSON.parse(fs.readFileSync(path.join(HERE, 'session.json'), 'utf8'));
  const securityCode = fs.readFileSync(path.join(HERE, 'env_materials', 'security_js_9deaa428.js'), 'utf8');

  console.log('== 浏览器采集真值 + 抢 seed ==');
  const { env, seed, sname, sts } = await collectFromBrowser();
  if (!seed) { console.log('!! 抢 seed 失败'); process.exit(1); }
  console.log('plugins 真值数:', env.plugins.length, '| mimeTypes:', env.mimeTypes.length, '| hc:', env.hc, '| dm:', env.dm, '| screen:', env.screen.width + 'x' + env.screen.height);
  console.log('seed ok | sname:', sname, '| sts:', sts);

  console.log('== vm 补环境(真值)执行 ==');
  const sandbox = createSandbox(env);
  const ctx = vm.createContext(sandbox);
  try { vm.runInContext(securityCode, ctx, { timeout: 15000 }); } catch (e) { console.log('执行异常(继续):', e.message.slice(0, 100)); }
  if (typeof sandbox.ABC !== 'function') { console.log('!! ABC 未挂'); process.exit(1); }

  const tsAdj = parseInt(sts) + (480 + new Date().getTimezoneOffset()) * 60000;
  const token = vm.runInContext(`String(new ABC().z(${JSON.stringify(seed)}, ${JSON.stringify(tsAdj)}))`, ctx, { timeout: 10000 });
  console.log('token len:', token.length, '| 前50:', token.slice(0, 50));

  console.log('== 验证(合并 cookie + 新 token) ==');
  const map = {};
  for (const src of [session.cookie, env.cookie]) {
    for (const p of src.split(';')) { const i = p.indexOf('='); if (i > 0) map[p.slice(0, i).trim()] = p.slice(i + 1).trim(); }
  }
  map['__zp_stoken__'] = encodeURIComponent(token);
  const cookieStr = Object.entries(map).map(([k, v]) => k + '=' + v).join('; ');

  const body = new URLSearchParams({ page: '2', pageSize: '15', city: '101280100', query: '爬虫', expectInfo: '', multiSubway: '', multiBusinessDistrict: '', position: '', jobType: '', salary: '', experience: '', degree: '', industry: '', scale: '', stage: '', scene: '1', encryptExpectId: '' }).toString();
  const resp = await fetch('https://www.zhipin.com/wapi/zpgeek/search/joblist.json?_=' + Date.now(), {
    method: 'POST',
    headers: {
      'accept': 'application/json, text/plain, */*',
      'content-type': 'application/x-www-form-urlencoded',
      'cookie': cookieStr,
      'origin': 'https://www.zhipin.com',
      'referer': 'https://www.zhipin.com/web/geek/jobs?query=%E7%88%AC%E8%99%AB&city=101280100',
      'user-agent': env.ua,
      'x-requested-with': 'XMLHttpRequest',
      'token': session.token,
      'zp_token': session.zp_token,
      'traceid': 'F-' + Math.random().toString(36).slice(2, 26),
    },
    body,
  });
  const json = await resp.json().catch(() => null);
  console.log('HTTP:', resp.status, '| code:', json && json.code, '| msg:', json && json.message, '| n:', json && json.zpData && json.zpData.jobList ? json.zpData.jobList.length : 0);
  if (json && json.code === 0) {
    console.log('>>> 真值补环境成功!闭环达成!');
    fs.writeFileSync(path.join(HERE, 'env_materials', 'collected_env.json'), JSON.stringify({ env, seed, sname, sts }, null, 2));
  } else {
    console.log('>>> 仍被拒。下一步:页面内 hook createElement 记录 z 的精确 DOM 读取');
  }
}
main().catch(e => { console.log('错误:', e.message); process.exit(1); });
