/**
 * 实验 I:页面内 hook createElement(Proxy 记录),采集 z() 的精确 DOM 需求清单(属性+值)
 *   1. 浏览器导航抢 SSR seed
 *   2. 页面建 iframe(name=zhipinFrame) -> hook 其 document.createElement 返回 Proxy 元素(记录 get/set)
 *   3. iframe 加载 security-js -> z(seed, tsAdj) -> token_page
 *   4. 页面内验证 token_page(实验A模式,应过) -> 证明 hook 不破坏生成
 *   5. 输出 DOM 访问清单(key=value) -> vm 按清单精确补
 */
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

async function main() {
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

  console.log('== 阶段1: 导航抢 SSR seed ==');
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
  if (!seed) { console.log('!! 抢 seed 失败'); process.exit(1); }
  console.log('seed ok | sname:', sname, '| sts:', sts);
  for (let i = 0; i < 25; i++) {
    try { const r = await pws.send('Runtime.evaluate', { expression: 'location.href', returnByValue: true }); if (r.result && String(r.result.value).includes('/web/geek/jobs')) break; } catch (e) {}
    await sleep(700);
  }
  await sleep(4000);

  console.log('== 阶段2: hook createElement + z() + 页面内验证 ==');
  const runSrc = `(async () => {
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

    // ---- hook createElement: canvas 用 Proxy 转发(属性读写都到真 canvas,方法记录) ----
    const elLog = [];
    const origCreate = doc.createElement.bind(doc);
    doc.createElement = function (tag) {
      if (String(tag).toLowerCase() === 'canvas') {
        const real = origCreate('canvas');
        const pxCanvas = new Proxy(real, {
          get(t, k) {
            if (k === 'getContext') {
              return (type, ...rest) => {
                elLog.push('canvas.getContext(' + JSON.stringify(type) + ')');
                const ctx = real.getContext(type, ...rest);
                if (!ctx) return null;
                // 记录型 ctx Proxy:方法调用记录+转发,属性 set/get 转发
                return new Proxy(ctx, {
                  get(ct, ck) {
                    const v = Reflect.get(ct, ck, ctx);
                    if (typeof v === 'function') {
                      return (...args) => {
                        const r = v.apply(ctx, args);
                        const rs = (r && typeof r === 'object') ? 'obj' : JSON.stringify(r);
                        elLog.push('ctx.' + String(ck) + '(' + JSON.stringify(args).slice(0, 100) + ') -> ' + String(rs).slice(0, 80));
                        return r;
                      };
                    }
                    return v;
                  },
                  set(ct, ck, val) {
                    elLog.push('ctx.' + String(ck) + ' = ' + JSON.stringify(String(val).slice(0, 60)));
                    return Reflect.set(ct, ck, val, ctx);
                  },
                });
              };
            }
            if (k === 'toDataURL') {
              return (...args) => {
                const v = real.toDataURL(...args);
                elLog.push('canvas.toDataURL(' + JSON.stringify(args).slice(0, 60) + ') -> len ' + v.length + ', head ' + v.slice(0, 60));
                return v;
              };
            }
            if (k === 'setAttribute') {
              return (kk, vv) => { elLog.push('canvas.setAttribute(' + kk + ',' + vv + ')'); try { real.setAttribute(kk, vv); } catch (e) {} };
            }
            if (k === 'isConnected') return true;
            if (k === 'parentNode' || k === 'parentElement') return null;
            if (k === 'appendChild') return (c) => c;
            if (k === 'removeChild') return () => {};
            const v = Reflect.get(t, k, real);
            return typeof v === 'function' ? v.bind(real) : v;
          },
          set(t, k, v) {
            if (typeof k === 'string') elLog.push('canvas.' + k + ' = ' + JSON.stringify(String(v).slice(0, 40)));
            return Reflect.set(t, k, v, real);
          },
        });
        return pxCanvas;
      }
      if (String(tag).toLowerCase() === 'iframe') {
        elLog.push('iframe created');
        return {
          name: '', style: {}, src: '',
          get contentWindow() { elLog.push('iframe.contentWindow -> null'); return null; },
          get contentDocument() { return null; },
          setAttribute() {}, getAttribute() { return null; },
          addEventListener() {}, removeEventListener() {},
          get isConnected() { return false; },
          appendChild(c) { return c; },
        };
      }
      return {
        tagName: String(tag).toUpperCase(), style: {},
        setAttribute() {}, getAttribute() { return null; },
        appendChild(c) { return c; }, removeChild() {},
        addEventListener() {}, removeEventListener() {},
        getElementsByTagName: () => [], innerHTML: '', textContent: '',
        get isConnected() { return true; },
      };
    };

    // ---- 加载 security-js(script 用原始 createElement 创建,绕过 hook) ----
    const loaded = await new Promise((resolve) => {
      const s = origCreate('script');
      s.src = '/web/passport/zp/security-js/' + sname + '.js';
      s.onload = () => resolve(true);
      s.onerror = () => resolve(false);
      doc.body.appendChild(s);
    });
    await sleep(400);
    const ABC = iframe.contentWindow.ABC;
    if (!loaded || typeof ABC !== 'function') return { err: 'ABC 失败' };

    // ---- security-js 加载完,z 调用前:把 body 换成 stub(z 的 DOM 操作不碰原生 API) ----
    const fakeChildren = [];
    const stubBody = {
      appendChild(c) { fakeChildren.push(c); return c; },
      removeChild(c) { const i = fakeChildren.indexOf(c); if (i >= 0) fakeChildren.splice(i, 1); return c; },
      get children() { return fakeChildren; },
      get childNodes() { return fakeChildren; },
      get childElementCount() { return fakeChildren.length; },
      style: {}, innerHTML: '', textContent: '', id: '', className: '',
      getElementsByTagName: () => [],
      addEventListener() {}, removeEventListener() {},
    };
    try { Object.defineProperty(doc, 'body', { get() { return stubBody; }, configurable: true }); } catch (e) {}
    try { Object.defineProperty(doc, 'documentElement', { get() { return { style: {}, getElementsByTagName: () => [], appendChild(c) { return c; } }; }, configurable: true }); } catch (e) {}

    // ---- z() 生成(hook 环境下) ----
    const tMine = String(new ABC().z(seed, tsAdj));

    // ---- 页面内验证(实验A模式) ----
    const pageToken = ((window._PAGE || {}).token || '').split('|')[0];
    const bst = getCookie('bst');
    const oldStoken = getCookie('__zp_stoken__');
    document.cookie = '__zp_stoken__=' + encodeURIComponent(tMine) + '; path=/; domain=.zhipin.com; max-age=230000';
    await sleep(300);
    const body = new URLSearchParams({ page: '2', pageSize: '15', city: '101280100', query: '爬虫', expectInfo: '', multiSubway: '', multiBusinessDistrict: '', position: '', jobType: '', salary: '', experience: '', degree: '', industry: '', scale: '', stage: '', scene: '1', encryptExpectId: '' }).toString();
    const resp = await fetch('https://www.zhipin.com/wapi/zpgeek/search/joblist.json?_=' + Date.now(), {
      method: 'POST', credentials: 'same-origin',
      headers: { 'accept': 'application/json, text/plain, */*', 'content-type': 'application/x-www-form-urlencoded', 'x-requested-with': 'XMLHttpRequest', 'token': pageToken, 'zp_token': bst, 'traceid': 'F-' + Math.random().toString(36).slice(2, 26) },
      body,
    });
    const json = await resp.json().catch(() => null);
    // 恢复
    document.cookie = '__zp_stoken__=' + oldStoken + '; path=/; domain=.zhipin.com; max-age=230000';
    iframe.remove();

    return {
      elLog,
      tMineLen: tMine.length,
      tMineHead: tMine.slice(0, 50),
      verify: { code: json && json.code, msg: json && json.message, n: json && json.zpData && json.zpData.jobList ? json.zpData.jobList.length : 0 },
    };
  })()`;

  const r = await pws.send('Runtime.evaluate', { expression: runSrc, returnByValue: true, awaitPromise: true });
  if (r.exceptionDetails) { console.log('!! 异常:', JSON.stringify(r.exceptionDetails.exception || {}).slice(0, 300)); process.exit(1); }
  const out = r.result.value;
  if (out.err) { console.log('!! 失败:', out.err); process.exit(1); }

  console.log('== z() 的 DOM 访问清单 ==');
  console.log(out.elLog.join('\n'));
  console.log('\n== token(hook 环境生成) ==');
  console.log('len:', out.tMineLen, '| 前50:', out.tMineHead);
  console.log('页面内验证:', JSON.stringify(out.verify));
  if (out.verify.code === 0) {
    console.log('>>> hook 不破坏生成,token 有效!上面清单 = vm 需要精确复刻的 DOM 读数');
    require('fs').writeFileSync(require('path').join(__dirname, 'env_materials', 'dom_access_log.json'), JSON.stringify(out.elLog, null, 2));
    console.log('清单已存 env_materials/dom_access_log.json');
  } else {
    console.log('>>> hook 破坏了生成(或 seed 失效)——Proxy 干扰了 z 的检测');
  }

  pws.close();
  await bws.send('Target.closeTarget', { targetId }).catch(() => {});
  bws.close();
}
main().catch(e => { console.log('错误:', e.message); process.exit(1); });
