/**
 * 对照实验 v2:先诊断 hook 注入链路,再决定是否继续对照
 * 诊断点:页面 URL / marker 注入 / __expLog / readyState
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
      setTimeout(() => { if (this.pending.has(id)) { this.pending.delete(id); rej(new Error('timeout ' + method)); } }, 60000);
    });
  }
  close() { try { this.ws.close(); } catch (e) {} }
}

const HOOK_SRC = `(function() {
  window.__marker = 'injected-' + Date.now();
  var log = { initial: null, sets: [] };
  try { log.initial = document.cookie; } catch (e) { log.initial = 'ERR:' + e.message; }
  var desc = Object.getOwnPropertyDescriptor(Document.prototype, 'cookie') || Object.getOwnPropertyDescriptor(document, 'cookie');
  if (desc && desc.set) {
    try {
      Object.defineProperty(document, 'cookie', {
        get: function() { return desc.get.call(this); },
        set: function(v) { log.sets.push(String(v)); desc.set.call(this, v); },
        configurable: true
      });
    } catch (e) { log.hookErr = String(e); }
  } else { log.hookErr = 'no cookie descriptor'; }
  window.__expLog = log;
})();`;

function parseCookie(str, name) {
  const m = String(str).match(new RegExp('(?:^|;\\s*)' + name + '=([^;]*)'));
  return m ? m[1] : null;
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
  console.log('page WS:', pageWsUrl ? '获取成功' : '失败');
  const pws = new WS(pageWsUrl);
  await pws.connect();

  // 注入 hook
  const addRes = await pws.send('Page.addScriptToEvaluateOnNewDocument', { source: HOOK_SRC });
  console.log('addScript 返回 identifier:', JSON.stringify(addRes));
  const navRes = await pws.send('Page.navigate', { url: 'https://www.zhipin.com/web/geek/job?query=%E7%88%AC%E8%99%AB&city=101280100' });
  console.log('navigate 返回 frameId:', navRes.frameId ? navRes.frameId.slice(0, 12) : JSON.stringify(navRes).slice(0, 80));

  // 等 URL 稳定(不依赖 cookie,直接轮询 URL)
  let lastUrl = '';
  for (let i = 0; i < 30; i++) {
    try {
      const r = await pws.send('Runtime.evaluate', { expression: 'location.href', returnByValue: true });
      lastUrl = String(r.result && r.result.value || '');
      if (lastUrl.includes('/web/geek/jobs')) break;
    } catch (e) { lastUrl = '(context 切换中)'; }
    await sleep(700);
  }
  await sleep(5000);

  // 诊断
  const diagSrc = `JSON.stringify({
    url: location.href.slice(0, 70),
    readyState: document.readyState,
    marker: window.__marker || null,
    hasExpLog: !!window.__expLog,
    initial: window.__expLog ? String(window.__expLog.initial || '').slice(0, 60) : null,
    setsCount: window.__expLog ? window.__expLog.sets.length : null,
    hookErr: window.__expLog ? (window.__expLog.hookErr || null) : null
  })`;
  const r = await pws.send('Runtime.evaluate', { expression: diagSrc, returnByValue: true, awaitPromise: true });
  console.log('== 诊断 ==');
  console.log(r.result && r.result.value);

  const diag = JSON.parse(r.result.value);
  if (!diag.marker) {
    console.log('!! init script 未执行(addScriptToEvaluateOnNewDocument 未生效或被反调试拦截)');
    pws.close(); await bws.send('Target.closeTarget', { targetId }).catch(() => {}); bws.close();
    process.exit(2);
  }
  if (diag.url.includes('about:blank')) {
    console.log('!! 页面被踢到 about:blank(反调试)');
    pws.close(); await bws.send('Target.closeTarget', { targetId }).catch(() => {}); bws.close();
    process.exit(2);
  }
  if (!diag.hasExpLog) {
    console.log('!! marker 在但 __expLog 不在(hook 内部异常)');
    pws.close(); await bws.send('Target.closeTarget', { targetId }).catch(() => {}); bws.close();
    process.exit(2);
  }

  // ===== hook 正常,继续完整对照 =====
  const rLog = await pws.send('Runtime.evaluate', { expression: 'JSON.stringify(window.__expLog)', returnByValue: true, awaitPromise: true });
  const expLog = JSON.parse(rLog.result.value);
  const seed = parseCookie(expLog.initial, '__zp_sseed__');
  const sname = parseCookie(expLog.initial, '__zp_sname__');
  const sts = parseCookie(expLog.initial, '__zp_sts__');
  let tEnv = null, tEnvRaw = null;
  for (const s of expLog.sets) {
    if (s.includes('__zp_stoken__=')) {
      const v = parseCookie(s, '__zp_stoken__');
      if (v) { tEnv = v; tEnvRaw = s; break; }
    }
  }
  console.log('== h() 的真实输入 ==');
  console.log('seed:', seed ? seed.slice(0, 24) + '...(len ' + seed.length + ')' : null);
  console.log('sname:', sname, '| sts:', sts);
  console.log('T_env 写入串:', tEnvRaw ? tEnvRaw.slice(0, 100) + '...' : '(未捕获)');
  if (!seed || !sts || !tEnv) { console.log('!! 输入/输出截获失败'); process.exit(1); }

  const tsAdj = parseInt(sts) + (480 + new Date().getTimezoneOffset()) * 60000;
  console.log('== 重放(tsAdj=' + tsAdj + ',sts=' + sts + ') ==');
  const replaySrc = `(async () => {
    const sleep = (ms) => new Promise(r => setTimeout(r, ms));
    const seed = ${JSON.stringify(seed)};
    const tsAdj = ${JSON.stringify(tsAdj)};
    const sname = ${JSON.stringify(sname)};
    const iframe = document.createElement('iframe');
    iframe.name = 'zhipinFrame';
    iframe.style.cssText = 'width:0;height:0;border:0;position:fixed;z-index:-100';
    document.body.appendChild(iframe);
    const doc = iframe.contentDocument;
    const loaded = await new Promise((resolve) => {
      const s = doc.createElement('script');
      s.src = '/web/passport/zp/security-js/' + sname + '.js';
      s.onload = () => resolve(true);
      s.onerror = () => resolve(false);
      doc.body.appendChild(s);
    });
    await sleep(400);
    const ABC = iframe.contentWindow.ABC;
    if (!loaded || typeof ABC !== 'function') return { err: 'ABC 获取失败 loaded=' + loaded };
    const z1 = new ABC().z(seed, tsAdj);
    const z2 = new ABC().z(seed, tsAdj);
    iframe.remove();
    return { z1: String(z1), z2: String(z2) };
  })()`;
  const r2 = await pws.send('Runtime.evaluate', { expression: replaySrc, returnByValue: true, awaitPromise: true });
  if (r2.exceptionDetails) { console.log('!! 重放异常:', JSON.stringify(r2.exceptionDetails.exception || {}).slice(0, 300)); process.exit(1); }
  const mine = r2.result.value;
  if (mine.err) { console.log('!! 重放失败:', mine.err); process.exit(1); }

  console.log('===== 判决 =====');
  console.log('确定性(z1===z2):', mine.z1 === mine.z2, '| z1 len:', mine.z1.length, '| z2 len:', mine.z2.length);
  const tDecoded = (() => { try { return decodeURIComponent(tEnv); } catch (e) { return tEnv; } })();
  console.log('T_mine 前60:', mine.z1.slice(0, 60));
  console.log('T_env  前60:', tEnv.slice(0, 60));
  if (mine.z1 === tEnv || mine.z1 === tDecoded) {
    console.log('>>> MATCH: 复刻正确 —— 37 的病因在上下文/资格,不在生成算法');
  } else {
    console.log('>>> MISMATCH: 逐字节对比');
    const a = mine.z1, b = tDecoded;
    let diffIdx = -1;
    for (let i = 0; i < Math.max(a.length, b.length); i++) { if (a[i] !== b[i]) { diffIdx = i; break; } }
    console.log('长度: T_mine=' + a.length + ' vs T_env=' + b.length);
    console.log('第一个差异位置:', diffIdx);
    if (diffIdx >= 0) {
      console.log('T_mine 差异处:', JSON.stringify(a.slice(Math.max(0, diffIdx - 8), diffIdx + 12)));
      console.log('T_env  差异处:', JSON.stringify(b.slice(Math.max(0, diffIdx - 8), diffIdx + 12)));
    }
    console.log('>>> MISMATCH: 生成不正确 —— "服务端不认手工 token"结论作废');
  }

  pws.close();
  await bws.send('Target.closeTarget', { targetId }).catch(() => {});
  bws.close();
}
main().catch(e => { console.log('错误:', e.message); process.exit(1); });
