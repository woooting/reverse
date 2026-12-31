/**
 * 实验 B:纯协议获取 SSR seed + 下载 security-js 原文(全程无浏览器)
 *   1. node fetch GET 搜索页(带登录 cookie)→ 响应 Set-Cookie 里的 SSR seed 三件套
 *   2. node fetch GET security-js/<sname>.js → 混淆 JS 原文
 *   3. 产物存盘: boss/env_materials/(seed.json / security_js_<sname>.js)
 */
const fs = require('fs');
const path = require('path');

const HERE = __dirname;
const OUT_DIR = path.join(HERE, 'env_materials');
const session = JSON.parse(fs.readFileSync(path.join(HERE, 'session.json'), 'utf8'));

const UA = session.userAgent;
const COOKIE = session.cookie; // 含 wt2/zp_at(10天有效) + 旧 stoken(无所谓,页面请求不靠它)

async function main() {
  fs.mkdirSync(OUT_DIR, { recursive: true });

  // ---- 1. GET 搜索页 ----
  const pageUrl = 'https://www.zhipin.com/web/geek/job?query=%E7%88%AC%E8%99%AB&city=101280100';
  const resp = await fetch(pageUrl, {
    redirect: 'follow',
    headers: {
      'accept': 'text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,image/webp,*/*;q=0.8',
      'accept-language': 'zh-CN,zh;q=0.9',
      'cookie': COOKIE,
      'referer': 'https://www.zhipin.com/',
      'user-agent': UA,
      'sec-fetch-dest': 'document',
      'sec-fetch-mode': 'navigate',
      'sec-fetch-site': 'same-origin',
      'sec-fetch-ua': '"Google Chrome";v="159", "Not/A)Brand";v="8", "Chromium";v="159"',
      'upgrade-insecure-requests': '1',
    },
  });
  const html = await resp.text();
  const setCookies = resp.headers.getSetCookie();
  console.log('== 页面请求 ==');
  console.log('状态:', resp.status, '| 最终URL:', resp.url.slice(0, 70));
  console.log('HTML 长度:', html.length, '| 含登录特征:', /geek\/jobs|__PAGE|李景豪/.test(html) ? '是' : '否(可能跳登录)');
  console.log('Set-Cookie 数量:', setCookies.length);

  const parse = (name) => {
    for (const sc of setCookies) {
      if (sc.startsWith(name + '=')) return sc.slice(name.length + 1).split(';')[0];
    }
    return null;
  };
  const seed = parse('__zp_sseed__');
  const sname = parse('__zp_sname__');
  const sts = parse('__zp_sts__');
  const stoken = parse('__zp_stoken__');
  console.log('SSR seed:', seed ? seed.slice(0, 24) + '...(len ' + seed.length + ')' : '(无)');
  console.log('sname:', sname, '| sts:', sts, '| 响应也种了 stoken:', !!stoken);

  if (!seed || !sname || !sts) {
    console.log('!! 未拿到 SSR seed,保存响应头与片段供排查');
    fs.writeFileSync(path.join(OUT_DIR, 'debug_page_resp.txt'), setCookies.join('\n---\n') + '\n\nHTML_HEAD:\n' + html.slice(0, 2000));
    process.exit(1);
  }

  // ---- 2. 下载 security-js ----
  const jsUrl = 'https://www.zhipin.com/web/passport/zp/security-js/' + sname + '.js';
  const jsResp = await fetch(jsUrl, {
    headers: {
      'accept': '*/*',
      'accept-language': 'zh-CN,zh;q=0.9',
      'cookie': COOKIE,
      'referer': pageUrl,
      'user-agent': UA,
      'sec-fetch-dest': 'script',
      'sec-fetch-mode': 'no-cors',
      'sec-fetch-site': 'same-origin',
    },
  });
  console.log('\n== security-js 请求 ==');
  console.log('URL:', jsUrl);
  console.log('状态:', jsResp.status, '| Content-Type:', jsResp.headers.get('content-type'));
  const jsText = await jsResp.text();
  console.log('JS 长度:', jsText.length, '| 含 ABC:', /ABC/.test(jsText) ? '是' : '否');

  if (jsResp.status !== 200 || !jsText || jsText.length < 100) {
    fs.writeFileSync(path.join(OUT_DIR, 'debug_js_resp.txt'), 'HTTP ' + jsResp.status + '\n' + jsText.slice(0, 3000));
    console.log('!! security-js 获取失败');
    process.exit(1);
  }

  // ---- 3. 存盘 ----
  fs.writeFileSync(path.join(OUT_DIR, 'seed.json'), JSON.stringify({ seed, sname, sts, capturedAt: Date.now() }, null, 2));
  fs.writeFileSync(path.join(OUT_DIR, 'security_js_' + sname + '.js'), jsText);
  console.log('\n== 产物 ==');
  console.log('seed.json + security_js_' + sname + '.js ->', OUT_DIR);
  console.log('tsAdj =', parseInt(sts) + (480 + new Date().getTimezoneOffset()) * 60000, '(本机东八区=sts原值)');
}
main().catch(e => { console.log('错误:', e.message); process.exit(1); });
