const fs = require('fs');
const path = require('path');
let raw = fs.readFileSync(path.join(__dirname, 'window_a.txt'), 'utf8');
// 1. 把源码里的 \uXXXX 字面转义解析成真实字符
raw = raw.replace(/\\u([0-9a-fA-F]{4})/g, (_, h) => String.fromCharCode(parseInt(h, 16)));
// 2. 去掉首尾引号
if (raw.startsWith('"')) raw = raw.slice(1);
if (raw.endsWith('"')) raw = raw.slice(0, -1);
// 3. 去掉所有空白（换行/空格是复制折行引入的，密文里不可能有：明文码点>=43，43+i+5 永远不可能是 32/10）
raw = raw.replace(/\s+/g, '');
const chars = Array.from(raw);
console.log('密文长度:', chars.length);

const B64 = new Set('ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/='.split(''));
function decode(c) {
  let out = '';
  for (let i = 0; i < chars.length; i++) out += String.fromCharCode(chars[i].codePointAt(0) - i - c);
  return out;
}

const b = decode(5);
const bad = [];
for (let i = 0; i < b.length; i++) if (!B64.has(b[i])) bad.push(i);
console.log('c=5 解码后非 base64 字符数:', bad.length, '/', b.length);
if (bad.length === 0) {
  console.log('=== window.b (base64) ===');
  console.log(b);
  console.log('=== atob 后的真实代码 ===');
  console.log(Buffer.from(b, 'base64').toString('utf8'));
} else {
  // 找出"合法前缀"到哪里为止，并展示坏字符分布
  let prefix = 0;
  while (prefix < b.length && B64.has(b[prefix])) prefix++;
  console.log('开头连续合法长度:', prefix);
  console.log('前 200 字符:', JSON.stringify(b.slice(0, 200)));
  console.log('坏位置样本(前20个):', bad.slice(0, 20).join(','));
  // 顺便扫一遍 c，看是不是 c 不对
  for (let c = -10; c <= 40; c++) {
    if (c === 5) continue;
    const t = decode(c);
    let ok = 0;
    for (const ch of t) if (B64.has(ch)) ok++;
    if (ok / t.length > 0.99) console.log('高命中候选 c =', c, (ok / t.length * 100).toFixed(2) + '%');
  }
}
