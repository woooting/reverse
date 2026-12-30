// v3: 用 f$x() 调用点做旋转 IIFE 锚，修正提取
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
// 旋转 IIFE：从 fCall 锚向前找 (function 候选，验证配对闭括号在锚之后且段内含 parseInt
function extractRotate(fCallIdx) {
  let s = fCallIdx;
  while (true) {
    const i = data.lastIndexOf('(function', s);
    if (i < 0) return null;
    const closeParen = matchBalanced(i, '(', ')');
    if (closeParen > fCallIdx) {
      const seg = data.slice(i, closeParen + 1);
      // 尾部调用
      let tail = data.slice(closeParen + 1, closeParen + 12);
      let full = seg;
      if (tail.startsWith('()')) full = data.slice(i, closeParen + 3);
      else if (/^\(\s*\)/.test(tail)) full = data.slice(i, closeParen + 3);
      if (full.includes('parseInt') && full.includes('push')) return full;
    }
    s = i;
  }
}

const modules = [
  { M: 'M$5', fCall: 1184734 },
  { M: 'M$4', fCall: 1259228 },
  { M: 'M$3', fCall: 1316023 },
  { M: 'M$2', fCall: 1525369 },
  { M: 'M$1', fCall: 1596740 },
];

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

for (const { M, fCall } of modules) {
  const mFn = extractFn(M);
  const fFn = extractFn('f$' + M.slice(2));
  const rot = extractRotate(fCall);
  if (!mFn || !fFn || !rot) { console.log(M, '提取失败', !!mFn, !!fFn, !!rot); continue; }
  console.log(M, '段长 f/m/rot:', fFn.length, mFn.length, rot.length);
  // 语法预检
  const code = fFn + '\n' + mFn + '\n' + rot + '\n';
  try { new Function(code); } catch (e) {
    console.log(M, '语法错误:', e.message.slice(0, 80));
    console.log('rot 开头:', JSON.stringify(rot.slice(0, 100)));
    console.log('rot 结尾:', JSON.stringify(rot.slice(-100)));
    continue;
  }
  try {
    vm.runInContext(code, sandbox, { timeout: 8000 });
    // 验证：直接调用形式
    const re = new RegExp(M.replace(/\$/g, '\\$') + '\\((\\d+)\\s*,\\s*"([^"]+)"\\)', 'g');
    let m2, samples = [];
    while ((m2 = re.exec(data)) !== null && samples.length < 4) {
      try {
        const v = vm.runInContext(M + '(' + m2[1] + ', "' + m2[2] + '")', sandbox);
        samples.push(m2[1] + ' => ' + JSON.stringify(String(v).slice(0, 50)));
      } catch (e) { samples.push(m2[1] + ' ERR ' + e.message.slice(0, 40)); }
    }
    console.log(M, '验证:', samples.length ? samples : '无直接调用样本');
  } catch (e) {
    console.log(M, '执行失败:', e.message.slice(0, 120));
  }
}
