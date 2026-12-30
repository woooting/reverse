// v4: 暴力旋转方案
// 1) vm 执行 f$x + M$x（原始数组）
// 2) 静态解析业务代理定义（function t(a,b,c,d,e){ return M$5(n-42, o) }）
// 3) 用代理调用样本暴力试旋转量（数组长度 L 次尝试），输出可打印 = 命中
const fs = require('fs');
const vm = require('vm');

const data = fs.readFileSync(require('path').join(__dirname, '../index-42e51312.js'), 'utf8');

function matchBalanced(startIdx, open, close) {
  let depth = 0, k = startIdx;
  while (k < data.length) {
    const c = data[k];
    if (c === '"' || c === "'" || c === '`') {
      const q = c; k++;
      while (k < data.length && data[k] !== q) { if (data[k] === '\\') k++; k++; }
    } else if (c === open) depth++;
    else if (c === close) { depth--; if (depth === 0) return k; }
    k++;
  }
  return -1;
}
function extractFn(name) {
  const i = data.indexOf('function ' + name + '(');
  if (i < 0) return null;
  const b = data.indexOf('{', i);
  const e = matchBalanced(b, '{', '}');
  return data.slice(i, e + 1);
}

const sandbox = {
  console: { log: () => {}, warn: () => {}, error: () => {} },
  setInterval: () => {}, setTimeout: () => {},
  atob: (s) => Buffer.from(s, 'base64').toString('binary'),
  btoa: (s) => Buffer.from(s, 'binary').toString('base64'),
  decodeURIComponent, encodeURIComponent, unescape, escape,
  parseInt, String, RegExp, Function, Number, Boolean, Math, Array, Object,
};
sandbox.window = sandbox; sandbox.globalThis = sandbox; sandbox.self = sandbox;
sandbox.navigator = { userAgent: 'Mozilla/5.0' };
vm.createContext(sandbox);

// 1) 解析代理定义: function X(p1..p5) { return M$Y(expr1, expr2) }
const proxies = []; // {name, target, args: [expr, expr]}
{
  const re = /function (\w)\((\w+),\s*(\w+),\s*(\w+),\s*(\w+),\s*(\w+)\)\s*\{\s*return (M\$\d)\(([^()]+)\)\s*\}/g;
  let m;
  while ((m = re.exec(data)) !== null) {
    proxies.push({ name: m[1], params: m.slice(2, 7), target: m[7], argsSrc: m[8] });
  }
}
console.log('代理定义数:', proxies.length);
console.log('样例:', JSON.stringify(proxies.slice(0, 3)));

// 2) 每个模块：执行 f+M，然后暴力旋转
const modules = ['M$5', 'M$4', 'M$3', 'M$2', 'M$1'];
for (const M of modules) {
  const fN = 'f$' + M.slice(2);
  const fFn = extractFn(fN), mFn = extractFn(M);
  if (!fFn || !mFn) { console.log(M, '提取失败'); continue; }
  const code = fFn + '\n' + mFn + '\n';
  try { new Function(code); } catch (e) { console.log(M, '语法错误'); continue; }
  try {
    vm.runInContext(code, sandbox, { timeout: 3000 });
  } catch (e) { console.log(M, '基础设施执行失败:', e.message.slice(0, 80)); continue; }

  // 该模块的代理
  const myProxies = proxies.filter(p => p.target === M);
  // 找一个代理的调用样本（带字符串 key 的）
  let sample = null;
  for (const p of myProxies) {
    const cre = new RegExp('\\b' + p.name + '\\(([^()]*(?:"[^"]*")[^()]*)\\)', 'g');
    let cm;
    while ((cm = cre.exec(data)) !== null) {
      const argsRaw = cm[1];
      // 解析 5 个参数
      const parts = argsRaw.match(/("[^"]*"|[^,\s][^,]*)/g);
      if (parts && parts.length === 5) {
        sample = { proxy: p, parts };
        break;
      }
    }
    if (sample) break;
  }
  if (!sample) { console.log(M, '无代理调用样本'); continue; }

  // 归一化样本 -> M 的实际 (idx, key)
  const { proxy, parts } = sample;
  const env = {};
  proxy.params.forEach((pn, i) => {
    const raw = parts[i].trim();
    env[pn] = raw.startsWith('"') ? raw.slice(1, -1) : Number(raw);
  });
  // argsSrc 形如 "n - 42, o"
  const [e1, e2] = proxy.argsSrc.split(',').map(s => s.trim());
  const evalArg = (expr) => {
    // 简单求值：替换变量
    try {
      return vm.runInContext('(function(' + proxy.params.join(',') + '){ return (' + expr + '); })(' +
        proxy.params.map(p => JSON.stringify(env[p])).join(',') + ')', vm.createContext({}));
    } catch { return undefined; }
  };
  const idx = evalArg(e1), key = evalArg(e2);
  console.log(M, '样本归一化: idx=', idx, 'key=', JSON.stringify(key));

  // 数组长度
  const arrLen = vm.runInContext(fN + '().length', sandbox);
  console.log(M, '数组长度:', arrLen);

  // 暴力旋转
  let found = -1, foundVal = null;
  for (let r = 0; r < arrLen; r++) {
    try {
      const v = vm.runInContext(M + '(' + idx + ', ' + JSON.stringify(key) + ')', sandbox, { timeout: 200 });
      if (typeof v === 'string' && v.length > 0 && /^[\x20-\x7e]+$/.test(v)) {
        found = r; foundVal = v; break;
      }
    } catch (e) {}
    // 旋转一步
    vm.runInContext('var __a = ' + fN + '(); __a.push(__a.shift());', sandbox);
  }
  if (found >= 0) {
    console.log(M, '★ 旋转量 =', found, '样本解码 =', JSON.stringify(foundVal));
  } else {
    console.log(M, '暴力旋转未命中');
  }
}
