// 调试：为什么 _0x524394 没被内联
const fs = require('fs');
const parser = require('@babel/parser');
const traverse = require('@babel/traverse').default;
const t = require('@babel/types');

const src = fs.readFileSync('step5_clean.js', 'utf8');
const ast = parser.parse(src);

traverse(ast, {
  VariableDeclarator(path) {
    if (!t.isIdentifier(path.node.id, { name: '_0x524394' })) return;
    const binding = path.scope.getBinding('_0x524394');
    console.log('violations:', binding.constantViolations.length);
    const assigns = new Map(), reads = [];
    let other = 0;
    for (const ref of binding.referencePaths) {
      const parent = ref.parent;
      if (!t.isMemberExpression(parent) || parent.object !== ref.node) { other++; continue; }
      if (!t.isStringLiteral(parent.property)) { other++; console.log('non-str prop:', parent.property.type, require('@babel/generator').default(parent.property).code.slice(0,60)); continue; }
      const key = parent.property.value;
      const gp = ref.parentPath.parent;
      if (t.isAssignmentExpression(gp) && gp.left === parent && gp.operator === '=') {
        if (assigns.has(key)) console.log('DUP KEY:', key);
        assigns.set(key, gp.right);
      } else {
        reads.push(key);
      }
    }
    console.log('assigns:', assigns.size, 'reads:', reads.length, 'other:', other);
    const readKeys = new Set(reads);
    const missing = [...readKeys].filter(k => !assigns.has(k));
    console.log('read keys missing assign:', missing.slice(0, 10));
    // 值类型统计
    const types = {};
    for (const [k, v] of assigns) { types[v.type] = (types[v.type] || 0) + 1; }
    console.log('value types:', types);
  }
});
