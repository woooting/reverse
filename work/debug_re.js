const fs = require('fs');
const src = fs.readFileSync('step9_pretty.js', 'utf8');
function extractFn(name) {
  const i = src.indexOf('function ' + name + '(');
  let depth = 0, k = src.indexOf('{', i);
  while (k < src.length) {
    const c = src[k];
    if (c === '"' || c === "'") {
      const q = c; k++;
      while (k < src.length && src[k] !== q) { if (src[k] === '\\') k++; k++; }
    } else if (c === '{') depth++;
    else if (c === '}') { depth--; if (depth === 0) return src.slice(i, k + 1); }
    k++;
  }
  return null;
}
const core = extractFn('_0x32429f');
console.log('core len:', core && core.length);
const re = /(_0x43c7c5|_0x192e95|_0x6ab624|_0x220bae)\([^,]+?,[^,]+?,[^,]+?,[^,]+?,\s*_0x1d151e\[_0x4d8411(?:\s*\+\s*(\d+))?\],\s*(\d+),\s*(-?\d+)\)/g;
let cnt = 0, mm;
while ((mm = re.exec(core)) !== null) cnt++;
console.log('匹配:', cnt);
const j = core.indexOf('_0x43c7c5(');
console.log(JSON.stringify(core.slice(j, j + 140)));
