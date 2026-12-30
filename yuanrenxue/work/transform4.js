// 最终清理：用 step5 提取的 _0x524394 映射表，内联所有引用 + 删除死分支
const fs = require('fs');
const parser = require('@babel/parser');
const traverse = require('@babel/traverse').default;
const t = require('@babel/types');
const generate = require('@babel/generator').default;

function parse(code) { return parser.parse(code); }
function gen(ast) { return generate(ast, { comments: false, jsescOption: { minimal: true } }).code; }

// ========== 1. 从 step5_clean.js 提取映射表 ==========
const mapAst = parse(fs.readFileSync('step5_clean.js', 'utf8'));
const PROXY_NAME = '_0x524394';
const valueMap = new Map(); // key -> {node}
traverse(mapAst, {
  AssignmentExpression(path) {
    const n = path.node;
    if (!t.isMemberExpression(n.left)) return;
    if (!t.isIdentifier(n.left.object, { name: PROXY_NAME })) return;
    if (!t.isStringLiteral(n.left.property)) return;
    if (n.operator !== '=') return;
    // 去重（每 key 只取第一次）
    if (!valueMap.has(n.left.property.value)) valueMap.set(n.left.property.value, n.right);
  }
});
console.log('map size:', valueMap.size);

// ========== 2. 变换循环 ==========
let code = fs.readFileSync('step6_final.js', 'utf8');

function oneRound(code) {
  const ast = parse(code);
  const ops = { eval: 0, call: 0, value: 0, fold: 0, clean: 0 };
  // 收集所有替换计划（槽位法）
  const jobs = [];

  traverse(ast, {
    BinaryExpression(path) {
      // _0x524394["k1"] === _0x524394["k2"]  →  k1 === k2（每个 key 只赋值一次，对象同一性）
      const n = path.node;
      if (n.operator !== '===' && n.operator !== '!==') return;
      const isProxy = (x) => t.isMemberExpression(x) && t.isIdentifier(x.object, { name: PROXY_NAME }) && t.isStringLiteral(x.property);
      if (isProxy(n.left) && isProxy(n.right)) {
        const k1 = n.left.property.value, k2 = n.right.property.value;
        let same = k1 === k2;
        // 字符串值不同 -> 不同；函数实例 -> 不同 key 不同
        if (k1 !== k2) {
          const v1 = valueMap.get(k1), v2 = valueMap.get(k2);
          if (t.isStringLiteral(v1) && t.isStringLiteral(v2) && v1.value === v2.value) same = true;
        }
        const result = n.operator === '===' ? same : !same;
        jobs.push({ slot: getSlot(path), node: t.booleanLiteral(result), kind: 'eval' });
      }
    }
  });

  traverse(ast, {
    CallExpression(path) {
      const n = path.node;
      if (!t.isMemberExpression(n.callee)) return;
      if (!t.isIdentifier(n.callee.object, { name: PROXY_NAME })) return;
      if (!t.isStringLiteral(n.callee.property)) return;
      const key = n.callee.property.value;
      const v = valueMap.get(key);
      if (!v) return;
      if (t.isFunctionExpression(v) && v.params.length === n.arguments.length) {
        const body = v.body.body;
        if (body.length === 1 && t.isReturnStatement(body[0]) && body[0].argument) {
          const expr = t.cloneNode(body[0].argument);
          let ok = true;
          for (let i = 0; i < v.params.length; i++) {
            const p = v.params[i];
            if (!t.isIdentifier(p)) { ok = false; break; }
            const cnt = countRefs(expr, p.name);
            const argSimple = t.isIdentifier(n.arguments[i]) || t.isLiteral(n.arguments[i]) || t.isStringLiteral(n.arguments[i]);
            if (cnt === 0 && !argSimple) ok = false; // 有副作用参数未使用，仍可安全（求值一次）——保守要求纯
            if (!argSimple && cnt > 1) ok = false;
          }
          if (ok) {
            for (let i = v.params.length - 1; i >= 0; i--) {
              replaceIdentDeep(expr, v.params[i].name, t.cloneNode(n.arguments[i]));
            }
            jobs.push({ slot: getSlot(path), node: expr, kind: 'call' });
            return;
          }
        }
      }
      if (t.isStringLiteral(v)) {
        // 字符串被调用？不可能，跳过
      }
    }
  });

  traverse(ast, {
    MemberExpression(path) {
      const n = path.node;
      if (!t.isIdentifier(n.object, { name: PROXY_NAME })) return;
      if (!t.isStringLiteral(n.property)) return;
      // 跳过赋值目标
      const pp = path.parent;
      if (t.isAssignmentExpression(pp) && pp.left === n) return;
      const v = valueMap.get(n.property.value);
      if (!v) return;
      if (t.isStringLiteral(v) || t.isNumericLiteral(v) || t.isBooleanLiteral(v)) {
        jobs.push({ slot: getSlot(path), node: t.cloneNode(v), kind: 'value' });
      } else if (t.isFunctionExpression(v)) {
        jobs.push({ slot: getSlot(path), node: t.cloneNode(v), kind: 'value' });
      }
    }
  });

  // 执行替换
  for (const j of jobs) {
    if (j.slot) { setSlot(j.slot, j.node); ops[j.kind]++; }
  }

  // 死分支删除 + 字符串折叠 + 空语句清理（重新 parse 避免缓存问题）
  const ast2 = parse(gen(ast));
  traverse(ast2, {
    IfStatement(path) {
      const test = path.node.test;
      if (t.isBooleanLiteral(test)) {
        if (test.value) path.replaceWith(path.node.consequent);
        else if (path.node.alternate) path.replaceWith(path.node.alternate);
        else path.remove();
        ops.eval++;
      }
    },
    BinaryExpression: {
      exit(path) {
        const n = path.node;
        if (n.operator === '+' && t.isStringLiteral(n.left) && t.isStringLiteral(n.right)) {
          path.replaceWith(t.stringLiteral(n.left.value + n.right.value));
          ops.fold++;
        }
      }
    },
    EmptyStatement(path) { path.remove(); ops.clean++; }
  });
  return [gen(ast2), ops];
}

// 槽位工具
function getSlot(path) {
  if (!path.parent) return null;
  return { parent: path.parent, key: path.key, index: path.container && Array.isArray(path.container) ? path.index : undefined, node: path.node };
}
function setSlot(slot, newNode) {
  if (slot.index !== undefined && slot.index !== null) slot.parent[slot.key][slot.index] = newNode;
  else slot.parent[slot.key] = newNode;
}
function countRefs(node, name) {
  let n = 0;
  (function walk(x) {
    if (!x || typeof x !== 'object') return;
    if (t.isIdentifier(x) && x.name === name) { n++; return; }
    for (const k in x) {
      if (k === 'loc' || k === 'start' || k === 'end' || k.includes('Comments')) continue;
      const v = x[k];
      if (Array.isArray(v)) v.forEach(walk);
      else if (v && typeof v === 'object' && v.type) walk(v);
    }
  })(node);
  return n;
}
function replaceIdentDeep(node, name, replacement) {
  (function walk(x) {
    if (!x || typeof x !== 'object') return;
    for (const k in x) {
      if (k === 'loc' || k === 'start' || k === 'end' || k.includes('Comments')) continue;
      const v = x[k];
      if (Array.isArray(v)) {
        for (let i = 0; i < v.length; i++) {
          if (t.isIdentifier(v[i]) && v[i].name === name) v[i] = t.cloneNode(replacement);
          else walk(v[i]);
        }
      } else if (v && typeof v === 'object' && v.type) {
        if (t.isIdentifier(v) && v.name === name) x[k] = t.cloneNode(replacement);
        else walk(v);
      }
    }
  })(node);
}

// 主循环
let round = 0;
while (round < 30) {
  const [out, ops] = oneRound(code);
  const total = ops.eval + ops.call + ops.value + ops.fold + ops.clean;
  console.log(`round ${round}:`, JSON.stringify(ops));
  code = out;
  if (total === 0) break;
  round++;
}
fs.writeFileSync('step8_final.js', code, 'utf8');
console.log('written step8_final.js, len =', code.length);
