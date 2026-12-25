// Step2: 还原 jsjiami 字符串池 _$UH，并替换回源码
const fs = require('fs');
const src = fs.readFileSync('d:/workspace/project/逆向/work/example1.pretty.js', 'utf8');

// 1. 提取 _0xac9d20('密文') 的参数（用 eval 拿原始字符串，避免转义问题）
const callMatch = src.match(/_0xac9d20\((('[\s\S]*?'))\);/);
if (!callMatch) throw new Error('未找到 _0xac9d20 调用');
const cipher = eval(callMatch[1]);
console.log('[1] 密文长度:', cipher.length, '首字符:', JSON.stringify(cipher[0]));

// 2. 原样复刻源里的解密函数 _0x48d4b5（纯函数，无环境依赖）
function decrypt(s) {
  const len = s.length;
  const out = new Array(len - 1);
  const off = s.charCodeAt(0) - 0x61;
  for (let i = 0, j = 1; j < len; ++j) {
    let c = s.charCodeAt(j);
    if (c >= 0x28 && c < 0x5c) {
      c += off;
      if (c >= 0x5c) c = c - 0x34;
    } else if (c >= 0x61 && c < 0x7f) {
      c += off;
      if (c >= 0x7f) c = c - 0x1e;
    }
    out[i++] = c;
  }
  return String.fromCharCode.apply(null, out);
}

// 3. 解密 → split('`') = _$UH 字符串池
const pool = decrypt(cipher).split('`');
console.log('[2] 字符串池条目数:', pool.length);
fs.writeFileSync('d:/workspace/project/逆向/work/example1.pool.json', JSON.stringify(pool, null, 1));

// 抽查关键索引
const probe = { '0x1f': null, '0x6c': null, '0xff': null, '0x27': null, '0x55': null };
for (const k of Object.keys(probe)) probe[k] = pool[parseInt(k, 16)];
console.log('[3] 抽查:', JSON.stringify(probe, null, 1));

// 4. 替换源码中的 _$UH[0xNN] / _0xceb4b2[0xNN] → 字符串字面量
let out = src, n1 = 0, n2 = 0;
out = out.replace(/_\$UH\[0x([0-9a-f]+)\]/g, (m, h) => {
  const i = parseInt(h, 16);
  if (i >= pool.length) return m;
  n1++;
  return JSON.stringify(pool[i]);
});
out = out.replace(/_0xceb4b2\[0x([0-9a-f]+)\]/g, (m, h) => {
  const i = parseInt(h, 16);
  if (i >= pool.length) return m;
  n2++;
  return JSON.stringify(pool[i]);
});
console.log(`[4] 替换 _$UH[...]: ${n1} 处, _0xceb4b2[...]: ${n2} 处`);
fs.writeFileSync('d:/workspace/project/逆向/work/example1.decoded.js', out);
console.log('[5] 输出:', 'd:/workspace/project/逆向/work/example1.decoded.js');
