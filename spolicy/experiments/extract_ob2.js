// v2: 括号配对精确提取三段（数组函数 -> 解码器 -> 旋转IIFE），按正确顺序执行
const fs = require('fs');
const vm = require('vm');

const data = fs.readFileSync(require('path').join(__dirname, '../index-42e51312.js'), 'utf8');

// 通用括号配对提取（支持跳过字符串/模板串）
function matchBalanced(start, open, close) {
  let depth = 0, k = start;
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
// 旋转 IIFE: (function(){...})(); 从 anchor 向前找 (function，再配对 ( )
function extractRotate(anchor) {
  const i = data.lastIndexOf('(function', anchor);
  if (i < 0) return null;
  // 找 (function 后面的闭括号 ) —— 整个 ( ... ) 是一个括号对
  const closeParen = matchBalanced(i, '(', ')');
  if (closeParen < 0) return null;
  // 后面跟 ()
  let rest = data.slice(closeParen + 1, closeParen + 3);
  if (rest.startsWith('()')) return data.slice(i, closeParen + 3);
  if (rest.startsWith('(')) { // }() 形式
    const e2 = matchBalanced(closeParen + 1, '(', ')');
    return data.slice(i, e2 + 1);
  }
  // 直接调用参数形式 (function(){}(args))
  return data.slice(i, closeParen + 1) + '();';
}

const modules = [
  { M: 'M$5', rotAnchor: 1185518 },
  { M: 'M$4', rotAnchor: 1259853 },
  { M: 'M$3', rotAnchor: 1316710 },
  { M: 'M$2', rotAnchor: 1526076 },
  { M: 'M$1', rotAnchor: 1597261 },
];

const sandbox = {
  console: { log: () => {}, warn: () => {}, error: () => {} },
  setInterval: () => {}, setTimeout: () => {},
  atob: (s) => Buffer.from(s, 'base64').toString('binary'),
  btoa: (s) => Buffer.from(s, 'binary').toString('base64'),
  decodeURIComponent, encodeURIComponent, unescape, escape,
  parseInt, String, RegExp, Function, Number, Boolean, Math,
};
sandbox.window = sandbox; sandbox.globalThis = sandbox; sandbox.self = sandbox;
vm.createContext(sandbox);

for (const { M, rotAnchor } of modules) {
  const mFn = extractFn(M);
  const fFn = extractFn('f$' + M.slice(2));
  const rot = extractRotate(rotAnchor);
  if (!mFn || !fFn || !rot) { console.log(M, '提取失败'); continue; }
  console.log(M, '段长 f/m/rot:', fFn.length, mFn.length, rot.length);
  try {
    // 顺序：数组函数 -> 解码器 -> 旋转
    vm.runInContext(fFn + '\n' + mFn + '\n' + rot + '\n', sandbox, { timeout: 5000 });
    // 用业务代码里的真实调用样本验证
    const re = new RegExp(M.replace(/\$/g, '\\$') + '\\((\\d+)\\s*,\\s*"([^"]+)"\\)', 'g');
    let m2, ok = 0, samples = [];
    while ((m2 = re.exec(data)) !== null && ok < 4) {
      try {
        const v = vm.runInContext(M + '(' + m2[1] + ', "' + m2[2] + '")', sandbox);
        samples.push(m2[1] + ' => ' + JSON.stringify(String(v).slice(0, 60)));
        ok++;
      } catch (e) {}
    }
    console.log(M, '验证:', ok > 0 ? 'OK' : '无直接调用样本', samples);
  } catch (e) {
    console.log(M, '执行失败:', e.message.slice(0, 120));
  }
}
