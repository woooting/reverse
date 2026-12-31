/**
 * 实验 J:vm 回放式补环境(最终方案)
 *   材料来自页面 hook 的真实记录:
 *     - canvas 2d 渲染指纹:toDataURL 真实输出(73134 字符,含字体/抗锯齿/emoji 渲染)
 *     - WebGL: getParameter(37445/37446) = 真实 GPU 字符串; getExtension 返回对象
 *     - canvas 属性序列: textBaseline/font/fillStyle + fillRect/fillText 固定参数
 *     - iframe: contentWindow = null(未挂载)
 *   vm 里按记录回放 -> z(seed) -> node fetch 验证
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

// 浏览器:抢 SSR seed + 采集 canvas 真实指纹(hook canvas 记录 toDataURL 全文)
async function collect() {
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
  for (let i = 0; i < 25; i++) {
    try { const r = await pws.send('Runtime.evaluate', { expression: 'location.href', returnByValue: true }); if (r.result && String(r.result.value).includes('/web/geek/jobs')) break; } catch (e) {}
    await sleep(700);
  }
  await sleep(4000);

  // 采集真实指纹:hook canvas 捕获 z 自己的渲染(toDataURL 全文 = 这台机器的真实 canvas 指纹)
  const collectSrc = `(async () => {
    const sleep = (ms) => new Promise(r => setTimeout(r, ms));
    const getCookie = (n) => (document.cookie.match(new RegExp('(?:^|;\\\\s*)' + n + '=([^;]*)')) || [])[1];
    const seed = ${JSON.stringify(seed)};
    const sname = ${JSON.stringify(sname)};
    const tsAdj = ${JSON.stringify(parseInt(sts) + (480 + new Date().getTimezoneOffset()) * 60000)};

    const iframe = document.createElement('iframe');
    iframe.name = 'zhipinFrame';
    iframe.style.cssText = 'width:0;height:0;border:0;position:fixed;z-index:-100';
    document.body.appendChild(iframe);
    const doc = iframe.contentDocument;
    const origCreate = doc.createElement.bind(doc);
    let capturedDataUrl = null, capturedVendor = null, capturedRenderer = null;
    doc.createElement = function (tag) {
      const el = origCreate(tag);
      if (String(tag).toLowerCase() !== 'canvas') return el;
      const px = new Proxy(el, {
        get(t, k) {
          if (k === 'getContext') {
            return (type) => {
              const ctx = t.getContext(type);
              if (!ctx || String(type) !== 'webgl') return ctx;
              return new Proxy(ctx, {
                get(ct, ck) {
                  const v = Reflect.get(ct, ck, ctx);
                  if (typeof v === 'function') return (...a) => {
                    const r = v.apply(ctx, a);
                    if (String(ck) === 'getParameter' && a[0] === 37445) capturedVendor = r;
                    if (String(ck) === 'getParameter' && a[0] === 37446) capturedRenderer = r;
                    return r;
                  };
                  return v;
                },
              });
            };
          }
          if (k === 'toDataURL') {
            return (...a) => { const v = t.toDataURL(...a); capturedDataUrl = v; return v; };
          }
          const v = Reflect.get(t, k, t);
          return typeof v === 'function' ? v.bind(t) : v;
        },
        set(t, k, v) { return Reflect.set(t, k, v, t); },
      });
      return px;
    };
    const loaded = await new Promise((resolve) => {
      const s = origCreate('script');
      s.src = '/web/passport/zp/security-js/' + sname + '.js';
      s.onload = () => resolve(true);
      s.onerror = () => resolve(false);
      doc.body.appendChild(s);
    });
    await sleep(400);
    const ABC = iframe.contentWindow.ABC;
    if (!loaded || typeof ABC !== 'function') return JSON.stringify({ err: 'ABC' });
    try { new ABC().z(seed, tsAdj); } catch (e) {}
    iframe.remove();
    return JSON.stringify({
      dataUrl: capturedDataUrl,
      webglVendor: capturedVendor,
      webglRenderer: capturedRenderer,
      cookie: document.cookie,
      ua: navigator.userAgent,
      languages: navigator.languages,
      hc: navigator.hardwareConcurrency, dm: navigator.deviceMemory,
      screen: { width: screen.width, height: screen.height, availWidth: screen.availWidth, availHeight: screen.availHeight, colorDepth: screen.colorDepth, pixelDepth: screen.pixelDepth },
      plugins: Array.from(navigator.plugins).map(p => p.name),
      mimeTypes: Array.from(navigator.mimeTypes).map(m => m.type),
      devicePixelRatio: window.devicePixelRatio,
    });
  })()`;
  const r = await pws.send('Runtime.evaluate', { expression: collectSrc, returnByValue: true, awaitPromise: true });
  const fingerprint = JSON.parse(r.result.value);
  pws.close();
  await bws.send('Target.closeTarget', { targetId }).catch(() => {});
  bws.close();
  return { seed, sname, sts, fingerprint };
}

function createSandbox(fp) {
  const sandbox = {};
  // ---- 原生伪装工具 ----
  const nativeFn = (fn, name) => {
    const f = fn;
    try { Object.defineProperty(f, 'toString', { value: () => 'function ' + name + '() { [native code] }', writable: true, configurable: true }); } catch (e) {}
    return f;
  };
  const setTag = (obj, tag) => { try { Object.defineProperty(obj, Symbol.toStringTag, { value: tag, configurable: true }); } catch (e) {} return obj; };

  sandbox.globalThis = sandbox;
  sandbox.window = sandbox;
  sandbox.self = sandbox;
  sandbox.top = sandbox;
  sandbox.parent = sandbox;
  sandbox.name = 'zhipinFrame';
  sandbox.origin = 'null';
  sandbox.length = 0;
  sandbox.devicePixelRatio = fp.devicePixelRatio;
  sandbox.innerWidth = 1536; sandbox.innerHeight = 776;
  sandbox.outerWidth = 1536; sandbox.outerHeight = 824;
  sandbox.chrome = { app: { isInstalled: false }, runtime: { id: undefined } };

  // ---- canvas 回放 ----
  const ctx2d = {
    canvas: null,
    textBaseline: 'alphabetic', font: '10px sans-serif', fillStyle: '#000000',
    strokeStyle: '#000000', lineWidth: 1, globalAlpha: 1, globalCompositeOperation: 'source-over',
    fillRect() {}, strokeRect() {}, clearRect() {}, fillText() {}, strokeText() {},
    beginPath() {}, closePath() {}, moveTo() {}, lineTo() {}, arc() {}, fill() {}, stroke() {},
    measureText: (t) => ({ width: String(t).length * 12, actualBoundingBoxAscent: 18, actualBoundingBoxDescent: 5 }),
    getImageData: () => ({ data: new Uint8ClampedArray(4), width: 1, height: 1 }),
    createLinearGradient: () => ({ addColorStop() {} }), createPattern: () => ({}),
    setTransform() {}, translate() {}, scale() {}, rotate() {}, save() {}, restore() {},
  };
  const webglCtx = {
    getExtension: (name) => (name ? {} : null),
    getParameter: (p) => {
      if (p === 37445) return fp.webglVendor;
      if (p === 37446) return fp.webglRenderer;
      return '';
    },
    getSupportedExtensions: () => ['WEBGL_debug_renderer_info'],
  };
  const makeCanvas = () => {
    const c = {
      width: 300, height: 150, style: {},
      getContext(type) { return String(type) === '2d' ? ctx2d : (String(type).includes('webgl') ? webglCtx : null); },
      toDataURL() { return fp.dataUrl; },
      toBlob(cb) { cb({ size: fp.dataUrl.length, type: 'image/png' }); },
      setAttribute() {}, getAttribute() { return null; },
      addEventListener() {}, removeEventListener() {},
      get isConnected() { return true; },
      appendChild(x) { return x; }, removeChild() {},
    };
    ctx2d.canvas = c;
    return c;
  };
  sandbox.document = {
    cookie: fp.cookie,
    referrer: 'https://www.zhipin.com/',
    title: '', domain: 'www.zhipin.com', URL: 'about:blank',
    readyState: 'complete', hidden: false, visibilityState: 'visible',
    createElement: (tag) => {
      const t = String(tag).toLowerCase();
      if (t === 'canvas') return makeCanvas();
      if (t === 'iframe') return { name: '', style: {}, src: '', get contentWindow() { return null; }, get contentDocument() { return null; }, setAttribute() {}, getAttribute() { return null; }, addEventListener() {}, removeEventListener() {}, get isConnected() { return false; }, appendChild(x) { return x; } };
      return { tagName: String(tag).toUpperCase(), style: {}, setAttribute() {}, getAttribute() { return null; }, appendChild(x) { return x; }, removeChild() {}, addEventListener() {}, removeEventListener() {}, getElementsByTagName: () => [], innerHTML: '', textContent: '', get isConnected() { return true; } };
    },
    getElementsByTagName: () => [], getElementById: () => null,
    querySelector: () => null, querySelectorAll: () => [],
    addEventListener: () => {}, removeEventListener: () => {},
    documentElement: { style: {}, clientWidth: fp.screen.width, clientHeight: fp.screen.height },
    body: { appendChild(x) { return x; }, removeChild() {}, style: {}, innerHTML: '', textContent: '', get children() { return []; }, get childNodes() { return []; }, get childElementCount() { return 0; }, getElementsByTagName: () => [], addEventListener() {} },
    head: { appendChild() {}, removeChild() {} },
  };
  sandbox.navigator = {
    userAgent: fp.ua,
    appVersion: '5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/159.0.0.0 Safari/537.36',
    appName: 'Netscape', appCodeName: 'Mozilla', vendor: 'Google Inc.',
    product: 'Gecko', productSub: '20030107', platform: 'Win32',
    language: fp.languages[0] || 'zh-CN', languages: fp.languages,
    webdriver: false, cookieEnabled: true, onLine: true,
    hardwareConcurrency: fp.hc, deviceMemory: fp.dm, maxTouchPoints: 0,
    plugins: (() => { const a = fp.plugins.map(n => ({ name: n, filename: '', description: '' })); a.item = (i) => a[i]; a.namedItem = () => null; a.refresh = () => {}; return a; })(),
    mimeTypes: (() => { const a = fp.mimeTypes.map(t => ({ type: t, suffixes: '', description: '' })); a.item = (i) => a[i]; a.namedItem = () => null; return a; })(),
    javaEnabled: () => false, sendBeacon: () => true,
  };
  sandbox.location = {
    href: 'about:blank', protocol: 'about:', host: '', hostname: '', port: '', pathname: 'blank',
    search: '', hash: '', origin: 'null',
    toString: () => 'about:blank', assign() {}, replace() {}, reload() {},
  };
  sandbox.screen = { ...fp.screen };
  setTag(sandbox.screen, 'Screen');
  sandbox.history = { length: 1, pushState() {}, replaceState() {} };
  setTag(sandbox.history, 'History');
  sandbox.performance = { now: nativeFn(() => Date.now(), 'now'), timeOrigin: Date.now(), timing: { navigationStart: Date.now() }, getEntries: () => [] };
  setTag(sandbox.performance, 'Performance');
  sandbox.localStorage = { length: 0, getItem: nativeFn(() => null, 'getItem'), setItem: nativeFn(() => {}, 'setItem'), removeItem: nativeFn(() => {}, 'removeItem'), key: nativeFn(() => null, 'key') };
  setTag(sandbox.localStorage, 'Storage');
  sandbox.sessionStorage = { length: 0, getItem: nativeFn(() => null, 'getItem'), setItem: nativeFn(() => {}, 'setItem'), removeItem: nativeFn(() => {}, 'removeItem'), key: nativeFn(() => null, 'key') };
  setTag(sandbox.sessionStorage, 'Storage');
  sandbox.setTimeout = nativeFn(setTimeout, 'setTimeout'); sandbox.clearTimeout = nativeFn(clearTimeout, 'clearTimeout');
  sandbox.setInterval = nativeFn(setInterval, 'setInterval'); sandbox.clearInterval = nativeFn(clearInterval, 'clearInterval');
  sandbox.requestAnimationFrame = nativeFn((cb) => setTimeout(cb, 16), 'requestAnimationFrame');
  sandbox.addEventListener = nativeFn(() => {}, 'addEventListener'); sandbox.removeEventListener = nativeFn(() => {}, 'removeEventListener');
  sandbox.alert = nativeFn(() => {}, 'alert'); sandbox.confirm = nativeFn(() => true, 'confirm'); sandbox.prompt = nativeFn(() => null, 'prompt');
  sandbox.matchMedia = nativeFn(() => ({ matches: false, media: '', addEventListener() {} }), 'matchMedia');
  sandbox.getComputedStyle = nativeFn(() => ({ getPropertyValue: () => '' }), 'getComputedStyle');
  sandbox.MutationObserver = class { observe() {} disconnect() {} };
  sandbox.console = { log() {}, warn() {}, error() {}, info() {}, debug() {}, trace() {} };
  sandbox.atob = nativeFn((s) => Buffer.from(String(s), 'base64').toString('binary'), 'atob');
  sandbox.btoa = nativeFn((s) => Buffer.from(String(s), 'binary').toString('base64'), 'btoa');
  sandbox.TextEncoder = TextEncoder; sandbox.TextDecoder = TextDecoder;
  // ---- 对象级 toStringTag 伪装 ----
  setTag(sandbox.document, 'HTMLDocument');
  setTag(sandbox.navigator, 'Navigator');
  setTag(sandbox.location, 'Location');
  // document/navigator 的函数属性批量 native 化(toString 伪装)
  const nativize = (obj) => {
    for (const k of Object.keys(obj)) {
      try {
        const v = obj[k];
        if (typeof v === 'function' && !v.__nat) {
          const nf = v;
          try { Object.defineProperty(nf, 'toString', { value: () => 'function ' + k + '() { [native code] }', configurable: true }); nf.__nat = true; } catch (e) {}
        }
      } catch (e) {}
    }
  };
  nativize(sandbox.document);
  nativize(sandbox.navigator);
  nativize(sandbox.location);
  return sandbox;
}

async function main() {
  const session = JSON.parse(fs.readFileSync(path.join(HERE, 'session.json'), 'utf8'));
  const securityCode = fs.readFileSync(path.join(HERE, 'env_materials', 'security_js_9deaa428.js'), 'utf8');

  console.log('== 采集:SSR seed + 真实指纹(canvas dataURL + WebGL)==');
  const { seed, sname, sts, fingerprint } = await collect();
  if (!seed) { console.log('!! seed 失败'); process.exit(1); }
  console.log('seed ok | dataURL len:', fingerprint.dataUrl.length, '| GPU:', fingerprint.webglRenderer.slice(0, 40));

  console.log('== vm 回放式补环境执行 ==');
  const sandbox = createSandbox(fingerprint);
  const ctx = vm.createContext(sandbox);
  try { vm.runInContext(securityCode, ctx, { timeout: 15000 }); } catch (e) { console.log('执行异常(继续):', e.message.slice(0, 100)); }
  if (typeof sandbox.ABC !== 'function') { console.log('!! ABC 未挂'); process.exit(1); }
  const tsAdj = parseInt(sts) + (480 + new Date().getTimezoneOffset()) * 60000;
  const token = vm.runInContext(`String(new ABC().z(${JSON.stringify(seed)}, ${JSON.stringify(tsAdj)}))`, ctx, { timeout: 10000 });
  console.log('token len:', token.length, '| 前50:', token.slice(0, 50));

  console.log('== 验证(合并 cookie + vm token) ==');
  const map = {};
  for (const src of [session.cookie, fingerprint.cookie]) {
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
      'user-agent': fingerprint.ua,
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
    console.log('\n>>> ====== 补环境闭环达成!======');
    console.log('    Node vm + 真实指纹回放 + SSR seed -> 合法 __zp_stoken__ -> 纯协议请求通过');
    fs.writeFileSync(path.join(HERE, 'env_materials', 'fingerprint.json'), JSON.stringify(fingerprint));
    console.log('指纹材料已存 env_materials/fingerprint.json');
  } else {
    console.log('>>> 仍被拒(回放还有缺口,如 measureText/其他检测)');
  }
}
main().catch(e => { console.log('错误:', e.message); process.exit(1); });
