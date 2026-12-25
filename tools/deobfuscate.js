// 通用反混淆器：字符串映射表 + 别名传播 + \u 解码
// 用法: node deobfuscate.js <混淆js> <string_table.txt> <输出js>
// 全局名/转发函数名自动探测（适配 fullpage 的 Vwtrj.$_CV、slide 的 lACSb.$_Ce 等）
//
// 别名传播规则（源自实测样本）：
//   var A = G.$_Ce                      → A 是解密函数别名
//   B = ['xxx'].concat(A)               → B[1] === A（烟雾混淆）
//   C = B[1]                            → C 也是别名
const fs = require('fs');

const [srcPath, tblPath, outPath] = process.argv.slice(2);
const src = fs.readFileSync(srcPath, 'utf8');

// 0. 探测全局名与转发函数名
const g = src.match(/^(\w+)\.\$_\w+=function/);
if (!g) { console.error('未识别混淆结构'); process.exit(1); }
const GNAME = g[1].replace(/\$/g, '\\$');
const gnameLit = g[1];
const fw = src.match(new RegExp(gnameLit.replace(/\$/g, '\\$') + '\\.(\\$_\\w+)=function\\(\\)\\{return typeof ' + gnameLit.replace(/\$/g, '\\$') + '\\.\\$_A_'));
const FWD = gnameLit + '.' + (fw ? fw[1] : '$_Ce');
console.log('探测: 全局=' + gnameLit + ' 转发=' + FWD);

// 1. 载入映射表
const table = new Map();
for (const line of fs.readFileSync(tblPath, 'utf8').split('\n')) {
  const m = line.match(/^(\d+):([\s\S]*)$/);
  if (m) table.set(+m[1], m[2]);
}
console.log('映射表 ' + table.size + ' 条');

// 2. 迭代收集解密函数的别名
const fwdEsc = FWD.replace(/[\\\^\$.*+?()[\]{}|]/g, '\\$&');
const aliases = new Set([FWD]);
const arrOf = new Set();
let grew = true;
while (grew) {
  grew = false;
  for (const m of src.matchAll(new RegExp('([\\$\\w]+)=' + fwdEsc + '\\b', 'g'))) {
    if (!aliases.has(m[1])) { aliases.add(m[1]); grew = true; }
  }
  for (const m of src.matchAll(/([\$\w]+)=\[[^\][]*\]\.concat\(([\$\w]+)\)/g)) {
    if (aliases.has(m[2]) && !arrOf.has(m[1])) { arrOf.add(m[1]); grew = true; }
  }
  for (const m of src.matchAll(/([\$\w]+)=([\$\w]+)\[1\]/g)) {
    if (arrOf.has(m[2]) && !aliases.has(m[1])) { aliases.add(m[1]); grew = true; }
  }
}
console.log('别名 ' + aliases.size + ' 个（直接引用 + concat/索引烟雾链）');

// 3. 替换所有 别名(数字) 调用
let count = 0, miss = 0;
let out = src;
for (const alias of aliases) {
  const esc = alias.replace(/[\\\^\$.*+?()[\]{}|]/g, '\\$&');
  out = out.replace(new RegExp(esc + '\\((\\d+)\\)', 'g'),
    (full, n) => {
      const v = table.get(+n);
      if (v === undefined) { miss++; return full; }
      count++;
      return JSON.stringify(v);
    });
}

// 4. 解码属性名 Unicode 转义（"$_..." → "$_"）
//    白名单外的字符保留转义：引号/反斜杠/行终结符会破坏字面量，
//    . - / 是正则元字符，保留转义在字符串和正则里语义都不变
const KEEP = new Set(['\n', '\r', '"', "'", '\\', '.', '-', '/', ' ', ' ']);
let uni = 0;
out = out.replace(/\\u([0-9a-fA-F]{4})/g, (full, h) => {
  const ch = String.fromCharCode(parseInt(h, 16));
  if (KEEP.has(ch)) return full;
  uni++;
  return ch;
});

fs.writeFileSync(outPath, out);
console.log('还原 ' + count + ' 处调用，' + miss + ' 处索引无值保留原样，解码 ' + uni + ' 处 \\u 转义');
console.log('已写入 ' + outPath);
