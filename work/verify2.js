// 从 step9_pretty.js 提取 MD5 函数族 + 入口逻辑，独立验证
const fs = require('fs');

const src = fs.readFileSync('step9_pretty.js', 'utf8');

// 按名称提取完整函数（花括号配对）
function extractFn(name) {
  const patterns = [
    `function ${name}(`,
  ];
  for (const p of patterns) {
    const i = src.indexOf(p);
    if (i < 0) continue;
    let depth = 0, k = src.indexOf('{', i), start = k;
    while (k < src.length) {
      const c = src[k];
      if (c === '"' || c === "'") {
        const q = c; k++;
        while (k < src.length && src[k] !== q) { if (src[k] === '\\') k++; k++; }
      } else if (c === '{') depth++;
      else if (c === '}') { depth--; if (depth === 0) return src.slice(i, k + 1); }
      k++;
    }
  }
  return null;
}

const fns = ['_0xe3d3db', '_0x571660', '_0x43c7c5', '_0x192e95', '_0x6ab624', '_0x220bae', '_0x6f55e0',
  '_0x32429f', '_0x1e187f', '_0x2ac12d', '_0x502746', '_0x4620be',
  '_0x52648f', '_0x4e4039', '_0x217afc', '_0x3e5c42'];

let code = 'var qz = [1];\n';  // truthy，让 MD5 用标准初始向量
for (const f of fns) {
  const body = extractFn(f);
  if (!body) { console.log('MISSING:', f); continue; }
  code += body + '\n';
}

// 重现入口
code += `
var ts = 1796709998788;
var cookieVal = "m" + "" + "=" + _0x3e5c42(ts) + "|" + ts + "; path=/";
console.log('[还原代码 cookie]', cookieVal);

const crypto = require('crypto');
const expected = crypto.createHash('md5').update(String(ts), 'utf8').digest('hex');
console.log('[标准 md5]        m=' + expected + '|' + ts);
console.log('[match]', cookieVal === 'm=' + expected + '|' + ts + '; path=/');
`;

fs.writeFileSync('verify2_run.js', code, 'utf8');
console.log('written verify2_run.js');
