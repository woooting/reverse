// 从 fullpage.js 提取 Vwtrj.$_AK / $_BS 的解密逻辑，长 decodeURI 字符串替换为占位符后打印
const fs = require('fs');
const path = process.argv[2];
const src = fs.readFileSync(path, 'utf8');

function show(name, startMark, endMark) {
  const s = src.indexOf(startMark);
  if (s < 0) { console.log(name + ': NOT FOUND'); return; }
  const e = src.indexOf(endMark, s);
  let body = src.slice(s, e > 0 ? e : s + 8000);
  body = body.replace(/decodeURI\('(?:[^'\\]|\\.)*'\)/g, "decodeURI('<%DATA%>')");
  console.log('==== ' + name + ' (raw len ' + (e - s) + ') ====');
  console.log(body);
  console.log();
}

show('$_AK', 'Vwtrj.$_AK=function()', 'Vwtrj.$_BS=function()');
show('$_BS', 'Vwtrj.$_BS=function()', 'Vwtrj.$_CV=function()');
