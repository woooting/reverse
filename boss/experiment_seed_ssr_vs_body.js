/**
 * 对照实验:SSR 导航种的 __zp_sseed__(浏览器) vs 37 body 的 zpData.seed(requests)
 * 两通道 seed 数值是否相同?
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
  // ---- 1. requests 拿 body seed(node fetch,游客) ----
  const UA = 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36';
  const r1 = await fetch('https://www.zhipin.com/wapi/zpgeek/search/joblist.json', {
    method: 'POST',
    headers: {
      'user-agent': UA, 'accept': 'application/json, text/plain, */*',
      'content-type': 'application/x-www-form-urlencoded',
      'origin': 'https://www.zhipin.com',
      'referer': 'https://www.zhipin.com/web/geek/jobs?query=python&city=101010100',
    },
    body: new URLSearchParams({ scene: '1', query: 'python', city: '101010100', experience: '', degree: '', industry: '', scale: '', salary: '', page: '1', pageSize: '15' }).toString(),
  });
  const j1 = await r1.json();
  const bodySeed = j1.zpData && j1.zpData.seed;
  console.log('== requests body seed :', bodySeed, '| ts:', j1.zpData && j1.zpData.ts, '| name:', j1.zpData && j1.zpData.name);
  console.log('   requests Set-Cookie:', r1.headers.get('set-cookie') || '(空)');

  // ---- 2. 浏览器导航抢 SSR seed ----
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

  let ssrSeed = null, sname = null, sts = null, stokenCookie = null;
  for (let i = 0; i < 150; i++) {
    try {
      const r = await pws.send('Runtime.evaluate', { expression: 'document.cookie', returnByValue: true });
      const c = String(r.result && r.result.value || '');
      if (!ssrSeed) {
        const m = c.match(/(?:^|;\s*)__zp_sseed__=([^;]*)/);
        if (m) {
          ssrSeed = m[1];
          sname = (c.match(/(?:^|;\s*)__zp_sname__=([^;]*)/) || [])[1];
          sts = (c.match(/(?:^|;\s*)__zp_sts__=([^;]*)/) || [])[1];
          console.log(`\n== SSR seed 抢到(第${i + 1}次轮询):`, decodeURIComponent(ssrSeed));
          console.log('   sname:', sname, '| sts:', sts);
        }
      } else if (!stokenCookie) {
        const m = c.match(/(?:^|;\s*)__zp_stoken__=([^;]*)/);
        if (m) { stokenCookie = decodeURIComponent(m[1]); console.log('== 页面已生成 __zp_stoken__(len ' + stokenCookie.length + ')'); break; }
      }
    } catch (e) {}
    await sleep(60);
  }
  pws.close();
  await bws.send('Target.closeTarget', { targetId }).catch(() => {});
  bws.close();

  // ---- 3. 对比 ----
  console.log('\n===== 对比 =====');
  console.log('requests body seed  :', bodySeed);
  console.log('SSR cookie seed     :', ssrSeed ? decodeURIComponent(ssrSeed) : '(未抢到)');
  if (ssrSeed && bodySeed) {
    const s = decodeURIComponent(ssrSeed);
    console.log('数值相同?           :', s === bodySeed);
    console.log('长度:               ', s.length, 'vs', bodySeed.length);
    // 逐位找第一个差异
    let i = 0; while (i < Math.min(s.length, bodySeed.length) && s[i] === bodySeed[i]) i++;
    console.log('公共前缀长度:        ', i, s.slice(0, Math.min(i, 30)) === bodySeed.slice(0, Math.min(i, 30)) ? `(${s.slice(0, Math.min(i, 24))}...)` : '');
  }
}
main().catch(e => { console.log('错误:', e.message); process.exit(1); });
