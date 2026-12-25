// 反混淆步骤1：定位边界 -> 执行 字符串数组+旋转IIFE+解码器 -> 替换所有解码调用为明文
const fs = require('fs');
const vm = require('vm');

const data = fs.readFileSync('d:/workspace/project/逆向/work/raw.js', 'utf8');

// 定位各部分边界
const arrStart = 0;
const rotateIifeStart = data.indexOf(';(function');
const decoderStart = data.indexOf('var $dbsm_0x35a0');
console.log({ len: data.length, rotateIifeStart, decoderStart });

// 解码器函数体结束：括号配对（跳过字符串）
function findFuncBodyEnd(s, from) {
  const j = s.indexOf('function', from);
  let k = s.indexOf('{', j);
  let depth = 0, inStr = null;
  while (k < s.length) {
    const c = s[k];
    if (inStr) {
      if (c === '\\') { k += 2; continue; }
      if (c === inStr) inStr = null;
    } else {
      if (c === '"' || c === "'") inStr = c;
      else if (c === '{') depth++;
      else if (c === '}') { depth--; if (depth === 0) return k; }
    }
    k++;
  }
  return -1;
}
const decoderBodyEnd = findFuncBodyEnd(data, decoderStart);
console.log('decoder body end:', decoderBodyEnd);
// '}...' 之后还有一个 ';' 以及可能的换行
let mainStart = decoderBodyEnd + 1;
while (data[mainStart] === ';') mainStart++;
console.log('main code starts at:', mainStart, '->', JSON.stringify(data.slice(mainStart, mainStart + 80)));

// 沙箱上下文
const sandbox = {
  console, Function, RegExp, String, Boolean, Number, parseInt,
  decodeURIComponent, encodeURIComponent,
  atob: (s) => Buffer.from(s, 'base64').toString('binary'),
  btoa: (s) => Buffer.from(s, 'binary').toString('base64'),
  setInterval: () => {}, setTimeout: () => {},
  document: { cookie: '' },
};
sandbox.globalThis = sandbox;
sandbox.window = sandbox;
vm.createContext(sandbox);

// 执行前缀（数组+旋转+解码器）
vm.runInContext(data.slice(0, mainStart), sandbox, { timeout: 15000 });

const decoder = sandbox['$dbsm_0x35a0'];

// 匹配所有 $dbsm_0x35a0('...','...') 调用
const callRe = /\$dbsm_0x35a0\(\s*('(?:[^'\\\r\n]|\\[\s\S])*'|"(?:[^"\\\r\n]|\\[\s\S])*")\s*,\s*('(?:[^'\\\r\n]|\\[\s\S])*'|"(?:[^"\\\r\n]|\\[\s\S])*")\s*\)/g;

let count = 0, failed = 0;
const failures = [];
const out = data.slice(mainStart).replace(callRe, (m, a1, a2) => {
  try {
    const idx = vm.runInContext('(' + a1 + ')', sandbox);
    const key = vm.runInContext('(' + a2 + ')', sandbox);
    const idxNum = typeof idx === 'string' ? parseInt(idx, 16) : idx;
    const val = decoder(idxNum, key);
    count++;
    return JSON.stringify(val);
  } catch (e) {
    failed++;
    if (failures.length < 5) failures.push(m.slice(0, 80) + ' // ' + e.message);
    return m;
  }
});

console.log('replaced:', count, 'failed:', failed);
failures.forEach(f => console.log('FAIL:', f));
fs.writeFileSync('d:/workspace/project/逆向/work/step1_strings.js', out, 'utf8');
console.log('written step1_strings.js, len =', out.length);
