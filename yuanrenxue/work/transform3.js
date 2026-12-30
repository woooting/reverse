// 最终版反混淆：每个 Pass 独立 parse/generate，避开 Babel binding 缓存坑
const fs = require('fs');
const parser = require('@babel/parser');
const traverse = require('@babel/traverse').default;
const t = require('@babel/types');
const generate = require('@babel/generator').default;

function parse(code) { return parser.parse(code); }
function gen(ast) { return generate(ast, { comments: false, jsescOption: { minimal: true } }).code; }

// 记录节点在父容器中的槽位（绕过 NodePath 的失效问题）
function getSlot(path) {
  if (!path.parent) return null;
  return { parent: path.parent, key: path.key, index: path.container && Array.isArray(path.container) ? path.index : undefined, node: path.node };
}
function setSlot(slot, newNode) {
  if (slot.index !== undefined && slot.index !== null) slot.parent[slot.key][slot.index] = newNode;
  else slot.parent[slot.key] = newNode;
}
// 从容器数组中删除匹配节点
function removeByNode(items) {
  for (const it of items) {
    if (!it || !it.slot) continue;
    const { parent, key, node } = it.slot;
    if (Array.isArray(parent[key])) {
      const idx = parent[key].indexOf(node);
      if (idx >= 0) parent[key].splice(idx, 1);
    } else if (parent[key] === node) {
      parent[key] = t.emptyStatement(); // 占位，后续 cleanup 删除
    }
  }
}
// 删除空的 VariableDeclaration（声明全被删掉的情况）
function pruneEmptyDecls(ast) {
  traverse(ast, {
    VariableDeclaration: {
      exit(path) {
        if (path.node.declarations.length === 0) {
          if (path.parentPath.isProgram() || path.parentPath.isBlockStatement()) path.remove();
          else path.replaceWith(t.emptyStatement());
        }
      }
    }
  });
}

// ---------- Pass A: 自底向上合并字符串拼接 ----------
function foldStrings(code) {
  const ast = parse(code);
  let n = 0;
  traverse(ast, {
    BinaryExpression: {
      exit(path) {
        const { node } = path;
        if (node.operator !== '+') return;
        if (t.isStringLiteral(node.left) && t.isStringLiteral(node.right)) {
          path.replaceWith(t.stringLiteral(node.left.value + node.right.value));
          n++;
        }
      }
    }
  });
  return [gen(ast), n];
}

// ---------- Pass B1: 别名归并 var Y = X（每轮一个，改完即止） ----------
function mergeAliases(code) {
  const ast = parse(code);
  let plan = null;
  traverse(ast, {
    VariableDeclarator(path) {
      if (plan) return;
      const { node } = path;
      if (!t.isIdentifier(node.id) || !t.isIdentifier(node.init)) return;
      const dstName = node.id.name, srcName = node.init.name;
      if (dstName === srcName) return;
      const b = path.scope.getBinding(dstName);
      if (!b || b.constantViolations.length > 0) return;
      for (const ref of b.referencePaths) {
        if (!t.isMemberExpression(ref.parent) || ref.parent.object !== ref.node) return;
      }
      plan = { path, refs: [...b.referencePaths], srcName };
    }
  });
  if (!plan) return [code, 0];
  if (plan.refs.length === 0) { plan.path.remove(); }
  else {
    for (const ref of plan.refs) ref.replaceWith(t.identifier(plan.srcName));
    plan.path.remove();
  }
  return [gen(ast), 1];
}

// ---------- Pass B2: 代理对象内联（每轮一个对象，改完即止） ----------
function inlineProxies(code) {
  const ast = parse(code);
  let inlined = 0;
  let applied = false;

  traverse(ast, {
    VariableDeclarator(path) {
      if (applied) return;
      const { node } = path;
      if (!t.isIdentifier(node.id)) return;
      if (!node.init || !t.isObjectExpression(node.init) || node.init.properties.length !== 0) return;
      const name = node.id.name;
      const binding = path.scope.getBinding(name);
      if (!binding || binding.constantViolations.length > 0) return;

      const assigns = new Map(); // key -> {value}
      const reads = []; // {memberNode, callArgs, callParentNode}
      let bad = false;
      for (const ref of binding.referencePaths) {
        const parent = ref.parent;
        if (!t.isMemberExpression(parent) || parent.object !== ref.node) { bad = true; break; }
        if (!t.isStringLiteral(parent.property)) { bad = true; break; }
        const key = parent.property.value;
        const gp = ref.parentPath.parent;
        if (t.isAssignmentExpression(gp) && gp.left === parent && gp.operator === '=') {
          if (assigns.has(key)) { bad = true; break; }
          assigns.set(key, { value: gp.right, stmtPath: ref.parentPath.parentPath });
        } else {
          reads.push({ memberNode: parent, memberPath: ref.parentPath });
        }
      }
      if (bad || assigns.size === 0) return;
      for (const r of reads) if (!assigns.has(r.memberNode.property.value)) return;

      // 收集替换计划：记录节点槽位 (parent, key, index)，避免 path 失效问题
      const declNode = path.node;
      const declSlot = getSlot(path);
      const jobs = [];
      const assignSlots = [];
      for (const [, info] of assigns) {
        assignSlots.push({ slot: getSlot(info.stmtPath), node: info.stmtPath.node });
      }
      for (const r of reads) {
        const key = r.memberNode.property.value;
        const valueNode = assigns.get(key).value;
        const callPath = r.memberPath.parentPath;
        const callNode = callPath && callPath.isCallExpression() ? callPath.node : null;

        if (callNode && callNode.callee === r.memberNode && t.isFunctionExpression(valueNode) && !valueNode.id) {
          const body = valueNode.body.body;
          if (body.length === 1 && t.isReturnStatement(body[0]) && body[0].argument) {
            const params = valueNode.params, args = callNode.arguments;
            if (params.length === args.length && params.every(p => t.isIdentifier(p))) {
              let safe = true;
              for (let i = 0; i < params.length; i++) {
                const cnt = countRefs(body[0].argument, params[i].name);
                const simple = isSimpleArg(args[i]);
                if (cnt > 1 && !simple) safe = false;
                if (cnt === 0 && !isPureArg(args[i])) safe = false; // 参数有副作用但未使用
              }
              if (safe) {
                jobs.push({ slot: getSlot(callPath), kind: 'inlineCall', valueNode, params, args });
                continue;
              }
            }
          }
          jobs.push({ slot: getSlot(r.memberPath), kind: 'value', valueNode });
        } else if (t.isFunctionExpression(valueNode) || isPureValue(valueNode)) {
          jobs.push({ slot: getSlot(r.memberPath), kind: 'value', valueNode });
        } else {
          // 有不支持的用法，放弃整个对象
          return;
        }
      }

      // 执行替换（直接改节点属性，绕过 path 机制）
      for (const j of jobs) {
        let newNode;
        if (j.kind === 'inlineCall') {
          newNode = t.cloneNode(j.valueNode.body.body[0].argument);
          for (let i = j.params.length - 1; i >= 0; i--) {
            replaceIdentDeep(newNode, j.params[i].name, t.cloneNode(j.args[i]));
          }
        } else {
          newNode = t.cloneNode(j.valueNode);
        }
        setSlot(j.slot, newNode);
        inlined++;
      }
      // 删除赋值语句与声明（直接改容器数组）
      removeByNode(assignSlots);
      removeByNode([declSlot ? { slot: declSlot, node: declNode } : null].filter(Boolean));
      applied = true; // 本轮只处理这一个对象
    }
  });
  if (applied) pruneEmptyDecls(ast);
  return [gen(ast), inlined];
}

function countRefs(node, name) {
  let n = 0;
  (function walk(x) {
    if (!x || typeof x !== 'object') return;
    if (t.isIdentifier(x) && x.name === name) { n++; return; }
    if (t.isFunction(x) && x !== node) {
      // 简化：不考虑遮蔽
    }
    for (const k in x) {
      if (k === 'loc' || k === 'start' || k === 'end' || k === 'leadingComments' || k === 'trailingComments') continue;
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
      if (k === 'loc' || k === 'start' || k === 'end' || k === 'leadingComments' || k === 'trailingComments') continue;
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
function isSimpleArg(node) {
  return t.isIdentifier(node) || t.isLiteral(node) || (t.isBinaryExpression(node) && isSimpleArg(node.left) && isSimpleArg(node.right));
}
function isPureArg(node) { return isSimpleArg(node); }
function isPureValue(node) {
  return t.isStringLiteral(node) || t.isNumericLiteral(node) || t.isBooleanLiteral(node) || t.isNullLiteral(node);
}

// ---------- Pass C: 常量求值 & 死分支删除 ----------
function safeEval(node) {
  if (t.isUnaryExpression(node) && node.operator === '!') {
    const inner = safeEval(node.argument);
    if (inner !== undefined) return !inner;
    if (t.isArrayExpression(node.argument) && node.argument.elements.length === 0) return false;
  }
  if (t.isArrayExpression(node) && node.argument?.elements?.length === 0) return true;
  if (t.isArrayExpression(node) && node.elements.length === 0) return true;
  if (t.isBooleanLiteral(node)) return node.value;
  if (t.isNullLiteral(node)) return false;
  if (t.isNumericLiteral(node)) return node.value !== 0 ? true : false;
  if (t.isBinaryExpression(node)) {
    const { left: l, right: r } = node;
    if (t.isStringLiteral(l) && t.isStringLiteral(r)) {
      switch (node.operator) {
        case '===': case '==': return l.value === r.value;
        case '!==': case '!=': return l.value !== r.value;
        case '+': return l.value + r.value;
      }
    }
    if (t.isNumericLiteral(l) && t.isNumericLiteral(r)) {
      switch (node.operator) {
        case '===': case '==': return l.value === r.value;
        case '!==': case '!=': return l.value !== r.value;
        case '<': return l.value < r.value;
        case '>': return l.value > r.value;
        case '<=': return l.value <= r.value;
        case '>=': return l.value >= r.value;
      }
    }
  }
  return undefined;
}
function evalConstants(code) {
  const ast = parse(code);
  let n = 0;
  traverse(ast, {
    IfStatement(path) {
      const ev = safeEval(path.node.test);
      if (ev === undefined) return;
      if (ev === true) path.replaceWith(path.node.consequent);
      else if (path.node.alternate) path.replaceWith(path.node.alternate);
      else path.remove();
      n++;
    },
    ConditionalExpression(path) {
      const ev = safeEval(path.node.test);
      if (ev === undefined) return;
      path.replaceWith(ev ? path.node.consequent : path.node.alternate);
      n++;
    }
  });
  return [gen(ast), n];
}

// ---------- Pass D: 控制流平坦化还原 ----------
function unflatten(code) {
  const ast = parse(code);
  let count = 0;
  traverse(ast, {
    WhileStatement(path) {
      const node = path.node;
      const isInf = (t.isBooleanLiteral(node.test) && node.test.value === true) ||
        (t.isNumericLiteral(node.test) && node.test.value !== 0) ||
        (safeEval(node.test) === true);
      if (!isInf) return;
      const body = node.body;
      if (!t.isBlockStatement(body) || body.body.length === 0) return;
      const sw = body.body[0];
      if (!t.isSwitchStatement(sw)) return;

      const disc = sw.discriminant;
      if (!(t.isMemberExpression(disc) && t.isIdentifier(disc.object) && disc.computed && t.isUpdateExpression(disc.property))) return;
      const seqName = disc.object.name;

      const binding = path.scope.getBinding(seqName);
      if (!binding || !binding.path.isVariableDeclarator()) return;
      const init = binding.path.node.init;
      if (!init || !t.isCallExpression(init) || !t.isMemberExpression(init.callee) ||
          !t.isStringLiteral(init.callee.object) || !t.isStringLiteral(init.arguments[0]) ||
          !t.isIdentifier(init.callee.property, { name: 'split' })) return;
      const order = init.callee.object.value.split(init.arguments[0].value);

      const cases = new Map();
      for (const c of sw.cases) {
        if (!c.test || !t.isStringLiteral(c.test)) return;
        cases.set(c.test.value, c.consequent);
      }
      const newBody = [];
      for (const step of order) {
        if (step === '') continue;
        const stmts = cases.get(step);
        if (!stmts) return;
        for (const s of stmts) {
          if ((t.isContinueStatement(s) || t.isBreakStatement(s)) && !s.label) continue;
          newBody.push(s);
        }
      }
      path.replaceWithMultiple(newBody);
      try { binding.path.remove(); } catch {}
      count++;
    }
  });
  return [gen(ast), count];
}

// ---------- Pass E: 清理空语句（保守） ----------
function cleanup(code) {
  const ast = parse(code);
  let n = 0;
  traverse(ast, {
    EmptyStatement(path) { path.remove(); n++; }
  });
  return [gen(ast), n];
}

// ---------- 主循环 ----------
let code = fs.readFileSync(process.argv[2] || 'step3_beautified.js', 'utf8');
let round = 0;
while (round < 2000) {
  let r, parts = [];
  [code, r] = foldStrings(code); parts.push(`fold=${r}`);
  [code, r] = mergeAliases(code); parts.push(`alias=${r}`);
  [code, r] = inlineProxies(code); parts.push(`inline=${r}`);
  [code, r] = evalConstants(code); parts.push(`eval=${r}`);
  [code, r] = unflatten(code); parts.push(`unflat=${r}`);
  [code, r] = cleanup(code); parts.push(`clean=${r}`);
  console.log(`round ${round}: ${parts.join(' ')}`);
  const total = parts.reduce((a, s) => a + (parseInt((s.match(/=(\d+)/) || [0, 0])[1]) || 0), 0);
  if (total === 0) break;
  round++;
}
fs.writeFileSync(process.argv[3] || 'step6_final.js', code, 'utf8');
console.log('written, len =', code.length, 'lines =', code.split('\n').length);
