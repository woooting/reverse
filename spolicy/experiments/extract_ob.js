// 提取并执行 spolicy bundle 的 5 个 OB 模块基础设施，验证解码器可用
const fs = require('fs');
const vm = require('vm');

const data = fs.readFileSync(require('path').join(__dirname, '../index-42e51312.js'), 'utf8');

// 花括号配对提取完整函数/块
function extractBlock(start) {
  let depth = 0, k = data.indexOf('{', start), began = k;
  while (k < data.length) {
    const c = data[k];
    if (c === '"' || c === "'" || c === '`') {
      const q = c; k++;
      while (k < data.length && data[k] !== q) { if (data[k] === '\\') k++; k++; }
    } else if (c === '{') depth++;
    else if (c === '}') { depth--; if (depth === 0) return data.slice(start, k + 1); }
    k++;
  }
  return null;
}

function extractFn(name) {
  const i = data.indexOf('function ' + name + '(');
  if (i < 0) return null;
  return extractBlock(i);
}

// 提取旋转 IIFE：从 push/shift 位置向前找最近的 (function
function extractRotate(anchor) {
  const i = data.lastIndexOf('(function', anchor);
  // 向前到语句开头（分号后）
  let s = i;
  while (s > 0 && data[s - 1] !== ';' && data[s - 1] !== '\n' && data[s-1] !== '}') s--;
  // 结束：}(); 或 }())
  const end1 = data.indexOf('}();', anchor);
  const end2 = data.indexOf('}())', anchor);
  let e = -1;
  if (end1 > 0 && (end2 < 0 || end1 < end2)) e = end1 + 4;
  else if (end2 > 0) e = end2 + 4;
  return data.slice(s, e);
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
  const fName = 'f$' + M.slice(2);
  const fFn = extractFn(fName);
  const rot = extractRotate(rotAnchor);
  if (!mFn || !fFn || !rot) { console.log(M, '提取失败', !!mFn, !!fFn, !!rot); continue; }
  console.log(M, '段长:', mFn.length, fFn.length, rot.length);
  try {
    const code = mFn + '\n' + rot + '\n' + fFn + '\n';
    vm.runInContext(code, sandbox, { timeout: 5000 });
    // 测试解码：M$x 定义里 n[t -= 381]，需要一个合法索引。从业务代码找真实调用样本
    // 先扫业务里的直接调用形式 M$5(数字, "key")
    const re = new RegExp(M.replace(/\$/g, '\\$') + '\\((\\d+)\\s*,\\s*"([^"]*)"\\)', 'g');
    let m2, ok = 0, fail = 0, samples = [];
    while ((m2 = re.exec(data)) !== null && ok + fail < 5) {
      try {
        const v = vm.runInContext(M + '(' + m2[1] + ', "' + m2[2] + '")', sandbox);
        samples.push(m2[1] + ' => ' + JSON.stringify(v));
        ok++;
      } catch (e) { fail++; }
    }
    // 代理调用形式也试：从 L$ 段找 t(0,0,939,"70CV") 类样本（无法直接归一化，先跳过）
    console.log(M, '直接调用样本:', samples.slice(0, 3));
  } catch (e) {
    console.log(M, '执行失败:', e.message.slice(0, 100));
  }
}
