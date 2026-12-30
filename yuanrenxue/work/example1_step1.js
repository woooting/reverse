// Step1: 剥 JSON 壳 → 格式化 → 结构侦察
const fs = require('fs');
const path = require('path');
const beautify = require('js-beautify').js;

const ROOT = path.resolve(__dirname, '..');
let raw = fs.readFileSync(ROOT + '/materials/q5/example-1.txt', 'utf8').trim();

// 剥 JSON 壳（开头是 " 说明是 JSON 字符串，\\x 双重转义）
if (raw.startsWith('"')) raw = JSON.parse(raw);
console.log('[1] 脱壳后长度:', raw.length);
console.log('[1] 开头120:', raw.slice(0, 120));
fs.writeFileSync(ROOT + '/work/example1.raw.js', raw);

const pretty = beautify(raw, { indent_size: 1, width: 120 });
fs.writeFileSync(ROOT + '/work/example1.pretty.js', pretty);
const lines = pretty.split('\n').length;
console.log('[2] 格式化完成:', lines, '行 ->', ROOT + '/work/example1.pretty.js');

// 结构侦察：关键标识符首次出现位置
const keys = ['_0x34bd', '_0x4664b4', '_$UH', '_$is', '_$zw', '_$tb', '_$aiding',
  'fromCharCode', 'atob', 'eval(', 'Date.parse', 'document', 'cookie', 'charCodeAt',
  'toString(16)', 'navigator', 'debugger', 'setInterval', 'XMLHttp', 'fetch('];
const arr = pretty.split('\n');
for (const k of keys) {
  const idx = arr.findIndex(l => l.includes(k));
  const cnt = arr.filter(l => l.includes(k)).length;
  console.log(`  ${k.padEnd(16)} 首现行 ${idx < 0 ? '-' : idx + 1}, 出现 ${cnt} 行`);
}
