// 单会话验证:裸 CDP + page-level WebSocket(每个 tab 独立 WS,直连 Runtime.evaluate)
const { spawn } = require('child_process');
const sleep = (ms) => new Promise(r => setTimeout(r, ms));

async function main() {
  const args = [
    '--remote-debugging-port=9223',
    '--user-data-dir=C:\\Users\\lijinghao\\.cache\\chrome-devtools-mcp\\chrome-profile',
    '--disable-blink-features=AutomationControlled', '--test-type',
    '--no-first-run', '--no-default-browser-check', '--disable-infobars',
    'about:blank',
  ];
  spawn('C:\\Program Files\\Google\\Chrome\\Application\\chrome.exe', args, { detached: true, stdio: 'ignore' }).unref();
  let ver = null;
  for (let i = 0; i < 40; i++) {
    try { const r = await fetch('http://127.0.0.1:9223/json/version', { signal: AbortSignal.timeout(1000) }); if (r.ok) { ver = await r.json(); break; } } catch (e) {}
    await sleep(500);
  }
  if (!ver) throw new Error('Chrome 未就绪');

  class WS {
    constructor(url) { this.url = url; this.id = 0; this.pending = new Map(); }
    connect() { return new Promise((res, rej) => { this.ws = new WebSocket(this.url); this.ws.onopen = () => res(); this.ws.onerror = () => rej(new Error('WS失败: ' + this.url)); this.ws.onmessage = (ev) => { const m = JSON.parse(ev.data); if (m.id && this.pending.has(m.id)) { const p = this.pending.get(m.id); this.pending.delete(m.id); m.error ? p.rej(new Error(m.error.message)) : p.res(m.result); } }; }); }
    send(method, params = {}) { const id = ++this.id; this.ws.send(JSON.stringify({ id, method, params })); return new Promise((res, rej) => { this.pending.set(id, { res, rej }); setTimeout(() => { if (this.pending.has(id)) { this.pending.delete(id); rej(new Error('timeout ' + method)); } }, 60000); }); }
    close() { try { this.ws.close(); } catch (e) {} }
  }

  // browser WS: 开 tab
  const bws = new WS(ver.webSocketDebuggerUrl);
  await bws.connect();
  const { targetId } = await bws.send('Target.createTarget', { url: 'https://www.zhipin.com/web/geek/job?query=%E7%88%AC%E8%99%AB&city=101280100' });

  // 等 /json/list 出现该 target,拿 page-level WS
  let pageWsUrl = null;
  for (let i = 0; i < 30; i++) {
    const list = await (await fetch('http://127.0.0.1:9223/json/list')).json();
    const hit = list.find(p => p.id === targetId || (p.webSocketDebuggerUrl || '').includes(targetId));
    if (hit) { pageWsUrl = hit.webSocketDebuggerUrl; break; }
    await sleep(500);
  }
  if (!pageWsUrl) throw new Error('未找到 page WS');
  const pws = new WS(pageWsUrl);
  await pws.connect();

  // 等页面加载+BOSS安全跳转完成
  for (let i = 0; i < 50; i++) {
    try { const r = await pws.send('Runtime.evaluate', { expression: 'document.readyState', returnByValue: true }); if (r.result && r.result.value === 'complete') break; } catch (e) {}
    await sleep(500);
  }
  for (let i = 0; i < 25; i++) {
    try { const r = await pws.send('Runtime.evaluate', { expression: 'location.href', returnByValue: true }); if (r.result && String(r.result.value).includes('/web/geek/jobs')) break; } catch (e) {}
    await sleep(700);
  }
  await sleep(4500);
  const r = await pws.send('Runtime.evaluate', { expression: `JSON.stringify({ url: location.href.slice(0,60), hasStoken: document.cookie.includes('__zp_stoken__'), tokenLen: ((window._PAGE||{}).token||'').split('|')[0].length, cards: document.querySelectorAll('[class*="job-card"]').length })`, returnByValue: true, awaitPromise: true });
  console.log('验证结果:', r.result.value);
  pws.close();
  await bws.send('Target.closeTarget', { targetId }).catch(() => {});
  bws.close();
  const ok = JSON.parse(r.result.value);
  if (ok.hasStoken && ok.cards > 0) { console.log('PASS: 页面正常,未被反调试踢出'); process.exit(0); }
  else { console.log('FAIL'); process.exit(1); }
}
main().catch(e => { console.log('错误:', e.message); process.exit(1); });
