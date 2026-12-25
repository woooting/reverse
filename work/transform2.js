// 增强版反混淆：字符串合并(exit) -> 别名归并 -> 代理内联 -> 常量求值/死分支删除 -> 平坦化还原
const fs = require('fs');
const parser = require('@babel/parser');
const traverse = require('@babel/traverse').default;
const t = require('@babel/types');
const generate = require('@babel/generator').default;

const src = fs.readFileSync(process.argv[2] || 'step3_beautified.js', 'utf8');
const ast = parser.parse(src);

// ---------- Pass A: 自底向上合并字符串拼接 ----------
function foldStrings() {
  let n = 0;
  traverse(ast, {
    BinaryExpression: {
      exit(path) {
        const { node } = path;
        if (node.operator !== '+') return;
        if (t.isStringLiteral(node.left) && t.isStringLiteral(node.right)) {
          path.replaceWith(t.stringLiteral(node.left.value + node.right.value));
          path.skipped = true;
          n++;
        }
      }
    }
  });
  return n;
}

// ---------- Pass B: 代理对象内联（含 var Y = X 别名归并） ----------
function inlineProxies() {
  let inlined = 0;

  // 1) 别名归并：var Y = X;（X 为空对象代理）将 Y 的引用改写为 X
  //    多轮处理链式别名
  for (let round = 0; round < 5; round++) {
    let merged = 0;
    traverse(ast, {
      VariableDeclarator(path) {
        const { node } = path;
        if (!t.isIdentifier(node.id) || !t.isIdentifier(node.init)) return;
        const srcName = node.init.name;
        const dstName = node.id.name;
        const b = path.scope.getBinding(dstName);
        if (!b) return;
        // dst 必须只赋值这一次（constant）
        if (b.constantViolations.length > 0) return;
        // dst 的所有引用必须是 MemberExpression.object
        for (const ref of b.referencePaths) {
          if (!t.isMemberExpression(ref.parent) || ref.parent.object !== ref.node) return;
        }
        // 替换引用
        for (const ref of b.referencePaths) {
          ref.replaceWith(t.identifier(srcName));
          merged++;
        }
        path.remove();
      }
    });
    if (merged === 0) break;
    inlined += merged;
  }

  // 2) 收集 X["k"] = value 定义（X 为 var 声明的空对象字面量，或 var X = {} 后多次赋值）
  //    要求：X 只以 X["k"] 属性形式被引用；每个 key 只赋值一次
  //    动作：把读取点 X["k"] 替换为 value；若父级是 CallExpression 且函数体是单 return，则内联展开
  const processed = new Set();
  let changed = true;
  while (changed) {
    changed = false;
    traverse(ast, {
      VariableDeclarator(path) {
        if (processed.has(path)) return;
        const { node } = path;
        if (!t.isIdentifier(node.id)) return;
        if (!node.init || !t.isObjectExpression(node.init) || node.init.properties.length !== 0) return;
        const name = node.id.name;
        const binding = path.scope.getBinding(name);
        if (!binding || binding.constantViolations.length > 0) return;

        // 收集引用：必须全是 X["k"] = v（赋值）或 X["k"]（读取）
        const assigns = new Map(); // key -> {path: assignExprPath, value}
        const reads = [];
        for (const ref of binding.referencePaths) {
          const parent = ref.parent;
          if (!t.isMemberExpression(parent) || parent.object !== ref.node) return;
          if (!t.isStringLiteral(parent.property)) return;
          const key = parent.property.value;
          const gp = ref.parentPath.parent;
          if (t.isAssignmentExpression(gp) && gp.left === parent && gp.operator === '=') {
            if (assigns.has(key)) return; // 同 key 多次赋值，跳过
            assigns.set(key, { path: ref.parentPath.parentPath, value: gp.right });
          } else {
            reads.push({ ref, key });
          }
        }
        if (assigns.size === 0) return;
        for (const r of reads) if (!assigns.has(r.key)) return; // 读未定义 key

        // 处理每个读取点
        for (const r of reads) {
          const memberPath = r.ref.parentPath; // X["k"]
          const info = assigns.get(r.key);
          const valueNode = info.value;
          const callPath = memberPath.parentPath;

          if (callPath && callPath.isCallExpression() && callPath.node.callee === memberPath.node
              && t.isFunctionExpression(valueNode) && !valueNode.id) {
            // 内联函数调用：函数体为单 return expr 时展开（参数安全检查）
            const body = valueNode.body.body;
            if (body.length === 1 && t.isReturnStatement(body[0]) && body[0].argument) {
              const expr = body[0].argument;
              const params = valueNode.params;
              const args = callPath.node.arguments;
              if (params.length === args.length && params.every(p => t.isIdentifier(p))) {
                let safe = true;
                // 检查每个参数：在 expr 中出现次数为 1，或 arg 为简单节点
                for (let i = 0; i < params.length; i++) {
                  const cnt = countRefs(expr, params[i].name);
                  const simple = t.isIdentifier(args[i]) || t.isLiteral(args[i]) ||
                    (t.isBinaryExpression(args[i]) && isPureBinary(args[i]));
                  if (cnt > 1 && !simple) safe = false;
                }
                if (safe) {
                  const newExpr = t.cloneNode(expr);
                  for (let i = params.length - 1; i >= 0; i--) {
                    replaceIdent(newExpr, params[i].name, t.cloneNode(args[i]));
                  }
                  callPath.replaceWith(newExpr);
                  changed = true; inlined++;
                  continue;
                }
              }
            }
            // 不能内联体：替换为函数引用（IIFE 形式保留）
            memberPath.replaceWith(t.cloneNode(valueNode));
            changed = true; inlined++;
          } else if (t.isFunctionExpression(valueNode) || t.isArrowFunctionExpression(valueNode)) {
            // 作为值使用：直接替换函数值
            memberPath.replaceWith(t.cloneNode(valueNode));
            changed = true; inlined++;
          } else if (isPureValue(valueNode)) {
            memberPath.replaceWith(t.cloneNode(valueNode));
            changed = true; inlined++;
          }
        }
        // 删除赋值语句 + var 声明
        for (const [, info] of assigns) {
          const st = info.path.parent && info.path.parentPath;
          if (st && st.isExpressionStatement && st.isExpressionStatement()) st.remove();
          else if (info.path) { try { info.path.remove(); } catch {} }
        }
        if (path.parentPath) { try { path.remove(); } catch {} }
        processed.add(path);
      }
    });
  }
  return inlined;
}

function countRefs(node, name) {
  let n = 0;
  const tmp = traverse;
  // 手动递归（避免依赖 traverse 缓存）
  (function walk(n2) {
    if (!n2 || typeof n2 !== 'object') return;
    if (t.isIdentifier(n2) && n2.name === name) { n++; return; }
    for (const k in n2) {
      if (k === 'loc' || k === 'start' || k === 'end') continue;
      const v = n2[k];
      if (Array.isArray(v)) v.forEach(walk);
      else if (v && typeof v === 'object' && v.type) walk(v);
    }
  })(node);
  return n;
}
function replaceIdent(node, name, replacement) {
  (function walk(n2) {
    if (!n2 || typeof n2 !== 'object') return;
    for (const k in n2) {
      if (k === 'loc' || k === 'start' || k === 'end') continue;
      const v = n2[k];
      if (Array.isArray(v)) {
        for (let i = 0; i < v.length; i++) {
          if (t.isIdentifier(v[i]) && v[i].name === name) v[i] = t.cloneNode(replacement);
          else walk(v[i]);
        }
      } else if (v && typeof v === 'object' && v.type) {
        if (t.isIdentifier(v) && v.name === name) n2[k] = t.cloneNode(replacement);
        else walk(v);
      }
    }
  })(node);
}
function isPureBinary(node) {
  if (!t.isBinaryExpression(node)) return false;
  const l = t.isIdentifier(node.left) || t.isLiteral(node.left) || isPureBinary(node.left);
  const r = t.isIdentifier(node.right) || t.isLiteral(node.right) || isPureBinary(node.right);
  return l && r;
}
function isPureValue(node) {
  return t.isStringLiteral(node) || t.isNumericLiteral(node) || t.isBooleanLiteral(node) || t.isNullLiteral(node);
}

// ---------- Pass C: 常量求值 & 死分支删除 ----------
function evalConstants() {
  let n = 0;
  traverse(ast, {
    IfStatement(path) {
      const test = path.node.test;
      // !![] 恒真 / ![] 恒假 / "a"==="b" 等
      const ev = safeEval(test);
      if (ev === undefined) return;
      if (ev === true) path.replaceWith(path.node.consequent);
      else if (ev === false) {
        if (path.node.alternate) path.replaceWith(path.node.alternate);
        else path.remove();
      }
      n++;
    },
    ConditionalExpression(path) {
      const ev = safeEval(path.node.test);
      if (ev === undefined) return;
      path.replaceWith(ev ? path.node.consequent : path.node.alternate);
      n++;
    },
    UnaryExpression: {
      exit(path) {
        if (path.node.operator === 'void' && t.isLiteral(path.node.argument)) {
          path.replaceWith(t.nullLiteral()); // void 0 -> null 展示（可选）
        }
      }
    }
  });
  return n;
}
function safeEval(node) {
  // !![] -> true, ![] -> false
  if (t.isUnaryExpression(node) && node.operator === '!') {
    const inner = safeEval(node.argument);
    if (inner !== undefined) return !inner;
    if (t.isArrayExpression(node.argument) && node.argument.elements.length === 0) return false; // ![]
  }
  if (t.isUnaryExpression(node) && node.operator === '!' && t.isArrayExpression(node.argument) && node.argument.elements.length === 0) {
    return false;
  }
  if (t.isArrayExpression(node) && node.elements.length === 0) return true; // [] 是 truthy
  if (t.isStringLiteral(node)) return node.value.length > 0 ? true : false;
  if (t.isBooleanLiteral(node)) return node.value;
  if (t.isNullLiteral(node)) return false;
  if (t.isBinaryExpression(node)) {
    const l = node.left, r = node.right;
    if ((t.isStringLiteral(l) && t.isStringLiteral(r))) {
      if (node.operator === '===' || node.operator === '==') return l.value === r.value;
      if (node.operator === '!==' || node.operator === '!=') return l.value !== r.value;
      if (node.operator === '+') return l.value + r.value;
    }
    if (t.isNumericLiteral(l) && t.isNumericLiteral(r)) {
      switch (node.operator) {
        case '===': case '==': return l.value === r.value;
        case '!==': case '!=': return l.value !== r.value;
        case '<': return l.value < r.value;
        case '>': return l.value > r.value;
        case '<=': return l.value <= r.value;
        case '>=': return l.value >= r.value;
        case '+': return l.value + r.value;
        case '-': return l.value - r.value;
        case '*': return l.value * r.value;
        case '/': return l.value / r.value;
        case '%': return l.value % r.value;
      }
    }
  }
  return undefined;
}

// ---------- Pass D: 控制流平坦化还原 ----------
function unflatten() {
  let count = 0;
  traverse(ast, {
    WhileStatement(path) {
      const node = path.node;
      const test = node.test;
      const isInf = (t.isBooleanLiteral(test) && test.value === true) ||
        (t.isNumericLiteral(test) && test.value !== 0) ||
        (t.isUnaryExpression(test) && test.operator === '!' && safeEval(test) === true);
      if (!isInf) return;
      const body = node.body;
      if (!t.isBlockStatement(body) || body.body.length === 0) return;
      const sw = body.body[0];
      if (!t.isSwitchStatement(sw)) return;

      // 分发器形态1: seq[i++]
      let seqName = null;
      const disc = sw.discriminant;
      if (t.isMemberExpression(disc) && t.isIdentifier(disc.object) && disc.computed && t.isUpdateExpression(disc.property)) {
        seqName = disc.object.name;
      }
      if (!seqName) return;

      const binding = path.scope.getBinding(seqName);
      if (!binding || !binding.path.isVariableDeclarator()) return;
      const init = binding.path.node.init;
      let order = null;
      if (init && t.isCallExpression(init) && t.isMemberExpression(init.callee) &&
          t.isStringLiteral(init.callee.object) && t.isStringLiteral(init.arguments[0]) &&
          t.isIdentifier(init.callee.property, { name: 'split' })) {
        order = init.callee.object.value.split(init.arguments[0].value);
      }
      if (!order) return;

      const cases = new Map();
      for (const c of sw.cases) {
        if (!c.test || !t.isStringLiteral(c.test)) return; // 有 default：放弃
        cases.set(c.test.value, c.consequent);
      }
      const newBody = [];
      for (const step of order) {
        if (step === '') continue;
        const stmts = cases.get(step);
        if (!stmts) return;
        for (const s of stmts) {
          if (t.isContinueStatement(s) && !s.label) continue; // 平坦化跳转
          if (t.isBreakStatement(s) && !s.label) continue;
          newBody.push(s);
        }
      }
      path.replaceWithMultiple(newBody);
      count++;
      // 清理 seq 定义
      try { binding.path.remove(); } catch {}
    }
  });
  return count;
}

// ---------- 主循环 ----------
let round = 0, total = 0;
while (round < 10) {
  const a = foldStrings();
  const b = inlineProxies();
  const c = evalConstants();
  const d = unflatten();
  const ops = a + b + c + d;
  console.log(`round ${round}: fold=${a} inline=${b} eval=${c} unflatten=${d}`);
  if (ops === 0) break;
  total += ops;
  round++;
}
console.log('total ops:', total);

const out = generate(ast, { comments: false, jsescOption: { minimal: true } }).code;
fs.writeFileSync(process.argv[3] || 'step5_clean.js', out, 'utf8');
console.log('written, len =', out.length, 'lines =', out.split('\n').length);
