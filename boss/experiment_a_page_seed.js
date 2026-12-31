/**
 * 实验 A:SSR seed_B + 页面内 z() 生成的 token 是否被服务端认可
 *
 *   1. 导航 + 60ms 轮询抢截 SSR 种的 seed_B(h() 消费前)
 *   2. 页面稳定后(h 已用 seed_B 生成 T_env 并写入 cookie)
 *   3. iframe 加载 security-js,用同一 seed_B 调 z() -> T_mine
 *   4. 把 cookie 的 __zp_stoken__ 覆盖为 encodeURIComponent(T_mine) -> fetch joblist -> code
 *   5. 恢复 T_env -> 再 fetch(对照组,应为 code=0)
 *
 * 判决:
 *   T_mine 过(且对照也过) -> 生成算法一直正确,之前 37 的病因 = seed 来源(非 SSR seed)
 *   T_mine 37(对照过)    -> z() 还有隐藏输入未对齐 -> 补环境前需页内打桩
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

  console.log('== 阶段1: 导航 + 抢截 SSR seed ==');
  await pws.send('Page.navigate', { url: 'https://www.zhipin.com/web/geek/job?query=%E7%88%AC%E8%99%AB&city=101280100' });
  let seed = null, sname = null, sts = null;
  for (let i = 0; i < 150; i++) {
    try {
      const r = await pws.send('Runtime.evaluate', { expression: 'document.cookie', returnByValue: true });
      const c = String(r.result && r.result.value || '');
      if (!seed) {
        const s = parseCookie(c, '__zp_sseed__');
        if (s) { seed = s; sname = parseCookie(c, '__zp_sname__'); sts = parseCookie(c, '__zp_sts__'); console.log(`  抓到 seed_B: ${sname}, sts=${sts}`); }
      } else if (!parseCookie(c, '__zp_sseed__')) { console.log('  seed_B 已被 h() 消费'); break; }
    } catch (e) {}
    await sleep(60);
  }
  if (!seed) { console.log('!! 没抢到 seed'); process.exit(1); }

  console.log('== 阶段2: 等页面稳定 ==');
  for (let i = 0; i < 40; i++) {
    try { const r = await pws.send('Runtime.evaluate', { expression: 'document.readyState', returnByValue: true }); if (r.result && r.result.value === 'complete') break; } catch (e) {}
    await sleep(500);
  }
  for (let i = 0; i < 25; i++) {
    try { const r = await pws.send('Runtime.evaluate', { expression: 'location.href', returnByValue: true }); if (r.result && String(r.result.value).includes('/web/geek/jobs')) break; } catch (e) {}
    await sleep(700);
  }
  await sleep(4000);

  console.log('== 阶段3: 生成 T_mine 并替换请求(含对照) ==');
  const tsAdj = parseInt(sts) + (480 + new Date().getTimezoneOffset()) * 60000;
  const runSrc = `(async () => {
    const sleep = (ms) => new Promise(r => setTimeout(r, ms));
    const getCookie = (n) => (document.cookie.match(new RegExp('(?:^|;\\\\s*)' + n + '=([^;]*)')) || [])[1];
    const setStoken = (rawValue) => { document.cookie = '__zp_stoken__=' + encodeURIComponent(rawValue) + '; path=/; domain=.zhipin.com; max-age=230000'; };
    const seed = ${JSON.stringify(seed)};
    const tsAdj = ${JSON.stringify(tsAdj)};
    const sname = ${JSON.stringify(sname)};

    // 1) 记录 T_env(页面自己的)
    const tEnv = getCookie('__zp_stoken__');
    if (!tEnv) return { err: '页面无 T_env' };

    // 2) iframe 生成 T_mine(同一 seed_B)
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
    if (!loaded || typeof ABC !== 'function') { iframe.remove(); return { err: 'ABC 获取失败' }; }
    const tMine = new ABC().z(seed, tsAdj);
    iframe.remove();
    if (!tMine) return { err: 'z 返回空' };

    // 3) 公共请求函数(完整头)
    const pageToken = ((window._PAGE || {}).token || '').split('|')[0];
    const bst = getCookie('bst');
    const doFetch = async (page) => {
      const body = new URLSearchParams({ page: String(page), pageSize: '15', city: '101280100', query: '爬虫', expectInfo: '', multiSubway: '', multiBusinessDistrict: '', position: '', jobType: '', salary: '', experience: '', degree: '', industry: '', scale: '', stage: '', scene: '1', encryptExpectId: '' }).toString();
      const resp = await fetch('https://www.zhipin.com/wapi/zpgeek/search/joblist.json?_=' + Date.now(), {
        method: 'POST', credentials: 'same-origin',
        headers: { 'accept': 'application/json, text/plain, */*', 'content-type': 'application/x-www-form-urlencoded', 'x-requested-with': 'XMLHttpRequest', 'token': pageToken, 'zp_token': bst, 'traceid': 'F-' + Math.random().toString(36).slice(2, 26) },
        body,
      });
      const json = await resp.json().catch(() => null);
      return { code: json && json.code, msg: json && json.message, n: json && json.zpData && json.zpData.jobList ? json.zpData.jobList.length : 0 };
    };

    // 4) 替换为 T_mine -> 请求 page=2
    setStoken(String(tMine));
    await sleep(300);
    const mineResult = await doFetch(2);

    // 5) 恢复 T_env -> 请求 page=3(对照)
    document.cookie = '__zp_stoken__=' + tEnv + '; path=/; domain=.zhipin.com; max-age=230000';
    await sleep(300);
    const envResult = await doFetch(3);

    return {
      tEnvHead: tEnv.slice(0, 40),
      tMineLen: String(tMine).length,
      tMineHead: String(tMine).slice(0, 40),
      mineResult, envResult,
    };
  })()`;
  const r = await pws.send('Runtime.evaluate', { expression: runSrc, returnByValue: true, awaitPromise: true });
  if (r.exceptionDetails) { console.log('!! 页面脚本异常:', JSON.stringify(r.exceptionDetails.exception || {}).slice(0, 300)); process.exit(1); }
  const out = r.result.value;
  if (out.err) { console.log('!! 失败:', out.err); process.exit(1); }

  console.log('== 结果 ==');
  console.log('T_env  前40:', out.tEnvHead);
  console.log('T_mine 前40:', out.tMineHead, '(len ' + out.tMineLen + ')');
  console.log('T_mine 请求:', JSON.stringify(out.mineResult));
  console.log('T_env  请求(对照):', JSON.stringify(out.envResult));

  console.log('===== 判决 =====');
  const mineOk = out.mineResult && out.mineResult.code === 0;
  const envOk = out.envResult && out.envResult.code === 0;
  if (mineOk && envOk) {
    console.log('>>> T_mine 通过: 生成算法一直正确! 之前 37 的病因 = seed 来源(非 SSR seed)。');
    console.log('    补环境目标明确: Node 沙箱跑 security-js + 用 SSR seed 调 z() 即可');
  } else if (!mineOk && envOk) {
    console.log('>>> T_mine 被拒但对照通过: z() 还有隐藏输入未对齐(即使真环境+SSR seed)。');
    console.log('    补环境前需在页面打桩收集 z 的环境访问(Proxy 记录),精确复刻执行上下文');
  } else {
    console.log('>>> 对照组也失败(' + JSON.stringify(out.envResult) + '): 会话状态异常(可能 stoken 窗口耗尽/额度),本轮实验无效,重跑');
  }

  pws.close();
  await bws.send('Target.closeTarget', { targetId }).catch(() => {});
  bws.close();
}
main().catch(e => { console.log('错误:', e.message); process.exit(1); });
