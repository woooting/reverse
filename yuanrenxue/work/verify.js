// 终极验证：执行原始混淆 JS（stub document），抓它种下的 cookie
const fs = require('fs');
const vm = require('vm');

const raw = fs.readFileSync('raw.js', 'utf8');

let cookieValue = null;
const sandbox = {
  console: { log: () => {}, warn: () => {}, error: () => {} },
  setInterval: () => {}, setTimeout: () => {},
  navigator: { vendorSub: '' },
  location: { hostname: 'yuanxuetang.com' },
  RegExp, String, Boolean, Number, parseInt, parseFloat,
  unescape, escape, encodeURIComponent, decodeURIComponent,
  atob: (s) => Buffer.from(s, 'base64').toString('binary'),
  btoa: (s) => Buffer.from(s, 'binary').toString('base64'),
  eval: (code) => {
    // 反调试 eval：qz 字节数组定义 console 破坏代码，跳过执行
    return undefined;
  },
  Function,
  history: { pushState: () => {} },
};
Object.defineProperty(sandbox, 'document', {
  get() { return { cookie: '' }; }
});
// document.cookie 需要 setter 捕获
sandbox.document = {
  set cookie(v) { cookieValue = v; },
  get cookie() { return cookieValue || ''; }
};
sandbox.window = sandbox;
sandbox.globalThis = sandbox;
sandbox.global = undefined; // 逼 _0x4c5e03 的 if(global) 抛错 -> catch -> vendorSub ''
vm.createContext(sandbox);

try {
  vm.runInContext(raw, sandbox, { timeout: 10000, displayErrors: true });
} catch (e) {
  console.log('[执行异常]', e.message);
}
console.log('[cookie]', cookieValue);

// 对比：标准 md5
const crypto = require('crypto');
const ts = '1796709998788';
const expected = crypto.createHash('md5').update(ts, 'utf8').digest('hex');
console.log('[expected] m=' + expected + '|' + ts);
console.log('[match]', cookieValue === 'm=' + expected + '|' + ts + '; path=/');
