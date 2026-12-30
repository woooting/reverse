// 生成「导出版」index-42e51312.js：在 5 个 M$x 解码器定义后插入无侵害导出
const fs = require('fs');

const data = fs.readFileSync(require('path').join(__dirname, '../index-42e51312.js'), 'utf8');

function matchBalanced(startIdx, open, close) {
  let depth = 0, k = startIdx;
  while (k < data.length) {
    const c = data[k];
    if (c === '"' || c === "'" || c === '`') {
      const q = c; k++;
      while (k < data.length && data[k] !== q) { if (data[k] === '\\') k++; k++; }
    } else if (c === open) depth++;
    else if (c === close) { depth--; if (depth === 0) return k; }
    k++;
  }
  return -1;
}

const insertions = [];
for (const M of ['M$5', 'M$4', 'M$3', 'M$2', 'M$1']) {
  const i = data.indexOf('function ' + M + '(');
  if (i < 0) { console.log(M, '未找到'); continue; }
  const b = data.indexOf('{', i);
  const e = matchBalanced(b, '{', '}');
  const hook = '\n;try{window.__ob=window.__ob||{};window.__ob["' + M + '"]=' + M +
    ';window.__ob["f$' + M.slice(2) + '"]=' + 'f$' + M.slice(2) + ';}catch(e){}';
  insertions.push({ pos: e + 1, hook });
  console.log(M, '定义', i, '-', e, '插入点', e + 1);
}

// 从后往前插入
insertions.sort((a, b) => b.pos - a.pos);
let out = data;
for (const { pos, hook } of insertions) {
  out = out.slice(0, pos) + hook + out.slice(pos);
}
fs.writeFileSync(require('path').join(__dirname, '../index-export.js'), out);
console.log('written index-export.js, len =', out.length);
