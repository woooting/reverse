// geetest.6.0.9.js 快速反混淆：解字符串表 → 替换调用 → 定位 gettype 消费
const fs = require('fs');
const s = fs.readFileSync('geetest.6.0.9.js', 'utf8');

// 1. 抽头部定义段（B2BB.y9r / z8z / R8z / L9r / function B2BB）到 z8z 完整结束
const zStart = s.search(/B2BB\.z8z\s*=\s*function/);
let i = s.indexOf('{', zStart), depth = 0, zEnd = -1;
for (; i < s.length; i++) {
  if (s[i] === '{') depth++;
  else if (s[i] === '}') { depth--; if (depth === 0) { zEnd = i; break; } }
}
const lStart = s.search(/B2BB\.L9r\s*=\s*function/);
i = s.indexOf('{', lStart); depth = 0;
let lEnd = -1;
for (; i < s.length; i++) {
  if (s[i] === '{') depth++;
  else if (s[i] === '}') { depth--; if (depth === 0) { lEnd = i; break; } }
}
const rStart = s.search(/B2BB\.R8z\s*=\s*function/);
i = s.indexOf('{', rStart); depth = 0;
let rEnd = -1;
for (; i < s.length; i++) {
  if (s[i] === '{') depth++;
  else if (s[i] === '}') { depth--; if (depth === 0) { rEnd = i; break; } }
}
const yStart = s.search(/B2BB\.y9r\s*=\s*function/);
i = s.indexOf('{', yStart); depth = 0;
let yEnd = -1;
for (; i < s.length; i++) {
  if (s[i] === '{') depth++;
  else if (s[i] === '}') { depth--; if (depth === 0) { yEnd = i; break; } }
}

// 切割段若紧跟 IIFE 尾巴 (任意参数) 则带全
const seg = (start, end) => {
  let code = s.slice(start, end + 1);
  if (s[end + 1] === '(') {
    let d2 = 0, j = end + 1;
    for (; j < s.length; j++) {
      if (s[j] === '(') d2++;
      else if (s[j] === ')') { d2--; if (d2 === 0) { j++; break; } }
    }
    code += s.slice(end + 1, j);
  }
  return code;
};
const head = ['function B2BB(){}',
  seg(yStart, yEnd), seg(zStart, zEnd),
  seg(rStart, rEnd), seg(lStart, lEnd)].join('\n');
eval(head);
console.log('表试探: R8z(0)=', JSON.stringify(B2BB.R8z(0)));
console.log('表试探: R8z(1)=', JSON.stringify(B2BB.R8z(1)));

// 2. 全表导出
const table = [];
for (let k = 0; k < 5000; k++) {
  const v = B2BB.R8z(k);
  if (v === undefined) break;
  table.push(v);
}
fs.writeFileSync('geetest_string_table.txt', table.map((v, k) => k + ':' + v).join('\n'));
console.log('表大小:', table.length);

// 3. 全文替换 <别名>.R8z(n) / <别名>.L9r(n) 调用
let out = s, cnt = 0, miss = 0;
out = out.replace(/([A-Za-z_$][\w$]*)\.(R8z|L9r)\((\d+)\)/g, (full, obj, fn, n) => {
  const v = table[+n] !== undefined ? table[+n] : table[+n];
  if (v === undefined) { miss++; return full; }
  cnt++;
  return JSON.stringify(v);
});
fs.writeFileSync('geetest.decoded.js', out);
console.log(`替换 ${cnt} 处，缺失 ${miss} 处 → geetest.decoded.js`);

// 4. 找 gettype 消费
for (const kw of ['gettype', 'aspect_radio']) {
  let hits = [], idx = -1;
  while ((idx = out.indexOf(kw, idx + 1)) !== -1) hits.push(idx);
  console.log(kw, '出现', hits.length, '处:', hits.slice(0, 6));
}
