/**
 * 对照实验 v3:不依赖 addScript,高频轮询抢截 h() 的真实输入
 *
 * 原理:
 *   SSR 响应 Set-Cookie 种 seed 三件套(HTTP 层,立即)
 *   h() 在 DOMContentLoaded 才消费它(JS 层,晚几百毫秒)
 *   -> 导航后 60ms 间隔轮询 document.cookie,抢在 h() 消费前抓 seed_B
 *   -> 页面稳定后读 cookie 里的 __zp_stoken__ = T_env(服务端认可的真 token)
 *   -> 用 seed_B + ts 重放 z() 两次(确定性),逐字节 diff T_mine vs T_env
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
  const pws = new WS(pageWsUrl);
  await pws.connect();

  console.log('== 阶段1: 导航 + 高频轮询抢截 seed ==');
  await pws.send('Page.navigate', { url: 'https://www.zhipin.com/web/geek/job?query=%E7%88%AC%E8%99%AB&city=101280100' });

  // 高频轮询:赶在 h()(DOMContentLoaded)之前抓到 seed 三件套
  let seed = null, sname = null, sts = null;
  let sawSeedAt = -1, lostSeedAt = -1, polls = 0;
  const t0 = Date.now();
  for (let i = 0; i < 150; i++) {  // 最多 9 秒
    polls++;
    try {
      const r = await pws.send('Runtime.evaluate', { expression: 'document.cookie', returnByValue: true });
      const c = String(r.result && r.result.value || '');
      if (!seed) {
        const s = parseCookie(c, '__zp_sseed__');
        if (s) {
          seed = s; sname = parseCookie(c, '__zp_sname__'); sts = parseCookie(c, '__zp_sts__');
          sawSeedAt = Date.now() - t0;
          console.log(`  抓到 seed! 轮询第${i}次, ${sawSeedAt}ms, sname=${sname}, sts=${sts}`);
        }
      } else if (!parseCookie(c, '__zp_sseed__')) {
        // seed 被 h() 消费掉了
        lostSeedAt = Date.now() - t0;
        console.log(`  seed 被消费(存活 ${lostSeedAt - sawSeedAt}ms 后消失)`);
        break;
      }
    } catch (e) { /* context 切换期,继续 */ }
    await sleep(60);
  }
  if (!seed) {
    console.log('!! 没抢到 seed(窗口太短),实验失败');
    pws.close(); await bws.send('Target.closeTarget', { targetId }).catch(() => {}); bws.close();
    process.exit(1);
  }

  console.log('== 阶段2: 等页面稳定,读取 T_env ==');
  for (let i = 0; i < 40; i++) {
    try { const r = await pws.send('Runtime.evaluate', { expression: 'document.readyState', returnByValue: true }); if (r.result && r.result.value === 'complete') break; } catch (e) {}
    await sleep(500);
  }
  for (let i = 0; i < 25; i++) {
    try { const r = await pws.send('Runtime.evaluate', { expression: 'location.href', returnByValue: true }); if (r.result && String(r.result.value).includes('/web/geek/jobs')) break; } catch (e) {}
    await sleep(700);
  }
  await sleep(4000);

  const rTok = await pws.send('Runtime.evaluate', { expression: `JSON.stringify({ url: location.href.slice(0,50), token: (document.cookie.match(/(?:^|;\\s*)__zp_stoken__=([^;]*)/)||[])[1] })`, returnByValue: true, awaitPromise: true });
  const tokInfo = JSON.parse(rTok.result.value);
  const tEnv = tokInfo.token;
  console.log('  页面:', tokInfo.url);
  console.log('  T_env len:', tEnv ? tEnv.length : null, '| 前50:', tEnv ? tEnv.slice(0, 50) : null);
  if (!tEnv) { console.log('!! T_env 未获取'); process.exit(1); }

  console.log('== 阶段3: 控制变量重放 z() ==');
  const tsAdj = parseInt(sts) + (480 + new Date().getTimezoneOffset()) * 60000;
  console.log('  入参: seed(len ' + seed.length + ') + tsAdj=' + tsAdj + '(sts=' + sts + ')');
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
      console.log('T_mine 差异处:', JSON.stringify(a.slice(Math.max(0, diffIdx - 10), diffIdx + 14)));
      console.log('T_env  差异处:', JSON.stringify(b.slice(Math.max(0, diffIdx - 10), diffIdx + 14)));
    }
    // 补充:对比 z1 的编码形态(cookie 里 stoken 是 URL 编码的)
    let encMatch = false;
    try { encMatch = encodeURIComponent(mine.z1) === tEnv; } catch (e) {}
    console.log('encodeURIComponent(T_mine)===T_env:', encMatch);
    console.log('>>> MISMATCH: 生成不正确 —— "服务端不认手工 token"结论作废');
  }

  pws.close();
  await bws.send('Target.closeTarget', { targetId }).catch(() => {});
  bws.close();
}
main().catch(e => { console.log('错误:', e.message); process.exit(1); });
