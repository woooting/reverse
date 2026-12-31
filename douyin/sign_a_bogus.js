#!/usr/bin/env node
/**
 * 本地生成抖音 web 端 a_bogus（补环境方案）
 * 用法：node sign_a_bogus.js "<不带 a_bogus 的完整 URL>"
 * 输出：带 a_bogus 的完整 URL
 *
 * 原理：在 jsdom 中加载抖音实际使用的 bdms_1.0.1.19_fix.js，
 * 通过 bdms.init({paths}) 开启对应路径的请求签名包装，
 * 调用其包装后的 fetch 从入参中截获已补上 a_bogus 的 URL。
 */
const fs = require('fs');
const path = require('path');
const { JSDOM, VirtualConsole } = require('jsdom');

const BDMS_PATH = path.join(__dirname, 'bdms_1.0.1.19_fix.js');
let bdmsCode = null;

async function signUrl(baseUrl, paths = ['/aweme/v1/web/']) {
  if (!bdmsCode) bdmsCode = fs.readFileSync(BDMS_PATH, 'utf8');

  const virtualConsole = new VirtualConsole();
  const dom = new JSDOM('<!DOCTYPE html><html><head></head><body></body></html>', {
    url: 'https://www.douyin.com/video/7626226229896678656',
    referrer: 'https://www.douyin.com/',
    pretendToBeVisual: true,
    runScripts: 'dangerously',
    virtualConsole
  });
  const w = dom.window;

  w.crypto.getRandomValues = (arr) => require('crypto').webcrypto.getRandomValues(arr);
  w.Headers = Headers;
  w.Request = Request;
  w.Response = Response;

  let capturedUrl = null;
  w.fetch = function (input) {
    capturedUrl = typeof input === 'string' ? input : (input && input.url);
    return Promise.resolve(new Response('{}', {
      status: 200,
      headers: { 'content-type': 'application/json' }
    }));
  };

  w.eval(bdmsCode);
  w.bdms.init({ paths, boe: false });
  await w.fetch(baseUrl, { credentials: 'include' });

  try { dom.window.close(); } catch (e) {}
  if (!capturedUrl) throw new Error('bdms did not capture request URL');
  return capturedUrl;
}

module.exports = { signUrl };

if (require.main === module) {
  const baseUrl = process.argv[2];
  if (!baseUrl) {
    console.error('Usage: node sign_a_bogus.js "<url without a_bogus>"');
    process.exit(1);
  }
  signUrl(baseUrl).then((url) => {
    process.stdout.write(url);
  }).catch((err) => {
    console.error(err && err.stack || err);
    process.exit(1);
  });
}
