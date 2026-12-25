// 从 step9 提取 core_md5 的完整轮次表，与真 MD5 对比
const fs = require('fs');
const src = fs.readFileSync('step9_pretty.js', 'utf8');

// 提取 _0x32429f 函数体
function extractFn(name) {
  const i = src.indexOf(`function ${name}(`);
  let depth = 0, k = src.indexOf('{', i);
  while (k < src.length) {
    const c = src[k];
    if (c === '"' || c === "'") { const q = c; k++; while (k < src.length && src[k] !== q) { if (src[k] === '\\') k++; k++; } }
    else if (c === '{') depth++;
    else if (c === '}') { depth--; if (depth === 0) return src.slice(i, k + 1); }
    k++;
  }
  return null;
}
const core = extractFn('_0x32429f');

// 匹配 _0x43c7c5(_0xd9d78e, _0x54bb5d, ..., x[i+N], s, t) 形式
// 提取后形如: fn(idx, s, t)
const re = /(_0x43c7c5|_0x192e95|_0x6ab624|_0x220bae)\([^,]+?,[^,]+?,[^,]+?,[^,]+?,\s*_0x1d151e\[_0x4d8411(?:\s*\+\s*(\d+))?\],\s*(\d+),\s*(-?\d+)\)/g;
const calls = [];
let m;
while ((m = re.exec(core)) !== null) {
  calls.push({ fn: m[1], idx: +(m[2] || 0), s: +m[3], t: +m[4] });
}
console.log('总调用数:', calls.length);

const fnName = { '_0x43c7c5': 'FF', '_0x192e95': 'GG', '_0x6ab624': 'HH', '_0x220bae': 'II' };

// 真 MD5 表
const T = [];
for (let i = 0; i < 64; i++) T[i] = Math.floor(Math.abs(Math.sin(i + 1)) * 4294967296) | 0;
const stdIdx = [
  ...Array.from({length: 16}, (_, i) => [i, 7, 12, 17, 22][i % 4]),      // FF idx
];
const stdFFidx = [0,1,2,3,4,5,6,7,8,9,10,11,12,13,14,15];
const stdFFs = [7,12,17,22];
const stdGGidx = [1,6,11,0,5,10,15,4,9,14,3,8,13,2,7,12];
const stdGGs = [5,9,14,20];
const stdHHidx = [5,8,11,14,1,4,7,10,13,0,3,6,9,12,15,2];
const stdHHs = [4,11,16,23];
const stdIIidx = [0,7,14,5,12,3,10,1,8,15,6,13,4,11,2,9];
const stdIIs = [6,10,15,21];

const expected = [];
for (let i = 0; i < 16; i++) expected.push({ r: 'FF', idx: stdFFidx[i], s: stdFFs[i % 4], t: T[i] });
for (let i = 0; i < 16; i++) expected.push({ r: 'GG', idx: stdGGidx[i], s: stdGGs[i % 4], t: T[16 + i] });
for (let i = 0; i < 16; i++) expected.push({ r: 'HH', idx: stdHHidx[i], s: stdHHs[i % 4], t: T[32 + i] });
for (let i = 0; i < 16; i++) expected.push({ r: 'II', idx: stdIIidx[i], s: stdIIs[i % 4], t: T[48 + i] });

let diffs = 0;
for (let i = 0; i < Math.min(calls.length, 64); i++) {
  const c = calls[i], e = expected[i];
  const r = fnName[c.fn];
  const ok = r === e.r && c.idx === e.idx && c.s === e.s && (c.t | 0) === (e.t | 0);
  if (!ok) {
    diffs++;
    if (diffs <= 10) console.log(`#${i}: got ${r}(${c.idx},${c.s},${c.t}) expect ${e.r}(${e.idx},${e.s},${e.t})`);
  }
}
console.log('差异数:', diffs, '/ 64');
