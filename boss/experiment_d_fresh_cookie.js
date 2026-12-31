/**
 * 实验 D:用浏览器最新 cookie 做 node fetch 页面请求,排查检查门触发条件
 *   浏览器只当"cookie 供应者"(最新 __zp_stoken__/bst 等),请求本身是纯 node
 *   - 若拿到 seed -> 检查门由旧 cookie 状态触发,纯协议可行(定期同步 cookie)
 *   - 若仍被挡 -> 检查门由 node 客户端特征(TLS指纹等)触发
 */
const sleep = (ms) => new Promise(r => setTimeout(r, ms));
const fs = require('fs');
const path = require('path');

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

async function getFreshCookieFromBrowser() {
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
  await pws.send('Page.navigate', { url: 'https://www.zhipin.com/web/geek/jobs?query=%E7%88%AC%E8%99%AB&city=101280100' });
  for (let i = 0; i < 40; i++) {
    try { const r = await pws.send('Runtime.evaluate', { expression: 'document.readyState', returnByValue: true }); if (r.result && r.result.value === 'complete') break; } catch (e) {}
    await sleep(500);
  }
  await sleep(3000);
  const r = await pws.send('Runtime.evaluate', { expression: 'document.cookie', returnByValue: true });
  const docCookie = String(r.result && r.result.value || '');
  pws.close();
  await bws.send('Target.closeTarget', { targetId }).catch(() => {});
  bws.close();
  return docCookie;
}

function parseCookieKV(docCookie) {
  const map = {};
  for (const part of docCookie.split(';')) {
    const i = part.indexOf('=');
    if (i > 0) map[part.slice(0, i).trim()] = part.slice(i + 1).trim();
  }
  return map;
}

async function main() {
  console.log('== 从浏览器拿最新 cookie ==');
  const docCookie = await getFreshCookieFromBrowser();
  const fresh = parseCookieKV(docCookie);
  console.log('非 HttpOnly cookie:', Object.keys(fresh).join(', '));

  const session = JSON.parse(fs.readFileSync(path.join(__dirname, 'session.json'), 'utf8'));
  const old = parseCookieKV(session.cookie);

  // 组合:浏览器最新的优先,HttpOnly(wt2/zp_at/wbg)从旧 session 补
  const merged = { ...old, ...fresh };
  const cookieStr = Object.entries(merged).map(([k, v]) => k + '=' + v).join('; ');
  console.log('合并 cookie 数:', Object.keys(merged).length, '| wt2:', !!merged.wt2, '| bst(新):', (fresh.bst || '').slice(0, 12), '| stoken(新):', (fresh.__zp_stoken__ || '').slice(0, 12));

  console.log('== node fetch 页面(新 cookie)==');
  const resp = await fetch('https://www.zhipin.com/web/geek/job?query=%E7%88%AC%E8%99%AB&city=101280100', {
    redirect: 'follow',
    headers: {
      'accept': 'text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,image/webp,*/*;q=0.8',
      'accept-language': 'zh-CN,zh;q=0.9',
      'cookie': cookieStr,
      'referer': 'https://www.zhipin.com/',
      'user-agent': session.userAgent,
      'sec-fetch-dest': 'document',
      'sec-fetch-mode': 'navigate',
      'sec-fetch-site': 'same-origin',
      'upgrade-insecure-requests': '1',
    },
  });
  const html = await resp.text();
  const setCookies = resp.headers.getSetCookie();
  console.log('状态:', resp.status, '| HTML 长度:', html.length, '| 检查页特征(browser-check):', /browser-check/.test(html) ? '仍是检查页' : '无');
  console.log('Set-Cookie 数:', setCookies.length, setCookies.map(s => s.split('=')[0]).join(','));
  const parse = (name) => { for (const sc of setCookies) { if (sc.startsWith(name + '=')) return sc.slice(name.length + 1).split(';')[0]; } return null; };
  const seed = parse('__zp_sseed__');
  console.log('SSR seed:', seed ? seed.slice(0, 24) + '... ✓✓✓' : '(无)');

  if (seed) {
    fs.writeFileSync(path.join(__dirname, 'env_materials', 'seed.json'), JSON.stringify({ seed, sname: parse('__zp_sname__'), sts: parse('__zp_sts__'), cookie: cookieStr, capturedAt: Date.now() }, null, 2));
    console.log('>>> 纯协议拿 seed 成功!已存 env_materials/seed.json(含可用 cookie)');
  } else {
    console.log('>>> 检查门由 node 客户端特征触发(TLS指纹),非 cookie 状态');
  }
}
main().catch(e => { console.log('错误:', e.message); process.exit(1); });
