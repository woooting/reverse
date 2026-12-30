// 步骤4：Babel AST 变换
//  - 字符串字面量拼接合并
//  - 代理对象内联（_0xX["key"] = function...; ... _0xX["key"](args)）
//  - 控制流平坦化还原（while+switch, 顺序分发数组）
const fs = require('fs');
const parser = require('@babel/parser');
const traverse = require('@babel/traverse').default;
const t = require('@babel/types');
const generate = require('@babel/generator').default;

const src = fs.readFileSync(process.argv[2] || 'step3_beautified.js', 'utf8');
const ast = parser.parse(src);

// ---------- Pass 1: 合并字符串拼接 ----------
function foldStrings(ast) {
  traverse(ast, {
    BinaryExpression(path) {
      if (path.node.operator !== '+') return;
      // 自底向上：先折叠子节点
      const l = path.get('left'), r = path.get('right');
      if (t.isBinaryExpression(l.node) && l.node.operator === '+') return; // 让 traverse 自己处理顺序
      if (t.isStringLiteral(l.node) && t.isStringLiteral(r.node)) {
        path.replaceWith(t.stringLiteral(l.node.value + r.node.value));
      }
    }
  });
  // 多次遍历处理链式拼接 a+b+c（traverse 会重新进入替换后的节点）
}

// ---------- Pass 2: 代理函数内联 ----------
// 模式：
//   var _0xX = {};
//   _0xX["k"] = function(a,b){ return a+b; };   // 或 var _0xX = {"k": function...}
//   ... _0xX["k"](A, B)  /  _0xX["k"]  作为值使用
function inlineProxies(ast) {
  let inlined = 0;
  traverse(ast, {
    // 收集：每个作用域内的 var obj = {}; obj["k"] = <value>;
    Scopable(path) {
      // 只处理 Program / FunctionBody 直接子语句，避免过深
    }
  });

  // 简化策略：遍历每条 _0xX["k"] = value 语句，向上查找同作用域内 var _0xX 声明，
  // 如果 _0xX 从未被整体引用（只以 ["k"] 属性访问），则把属性值记录并内联所有 _0xX["k"] 引用。
  traverse(ast, {
    AssignmentExpression(path) {
      const node = path.node;
      if (!t.isMemberExpression(node.left)) return;
      if (!t.isIdentifier(node.left.object)) return;
      if (!t.isStringLiteral(node.left.property)) return;
      const objName = node.left.object.name;
      const key = node.left.property.value;

      // 找到 obj 的声明 var obj = {} 或 var obj = {...}
      const binding = path.scope.getBinding(objName);
      if (!binding || !binding.path.isVariableDeclarator()) return;
      const init = binding.path.node.init;
      if (!init || !(t.isObjectExpression(init) && init.properties.length === 0) && !t.isNullLiteral(init) && !t.isObjectExpression(init)) return;
      if (init && t.isObjectExpression(init) && init.properties.length > 0) return; // 声明时已有属性，复杂情况跳过

      // 检查引用方式：所有 referencePath 必须是 MemberExpression 的 object，且 property === key 之一
      // 收集该对象所有 key 的赋值
      // 简单起见：只处理「赋值后、同一作用域内仅做 _0xX["k"](args) 调用或取值」的情况
    }
  });

  // 实际实现：两阶段。
  // 阶段A：扫描所有 `X["k"] = v`（X 为 var 声明的空对象字面量），建立 X -> {k: vNode}
  const objDefs = new Map(); // objName -> Map(key -> {assignPath, valuePath})
  traverse(ast, {
    AssignmentExpression(path) {
      const node = path.node;
      if (!t.isMemberExpression(node.left)) return;
      if (!t.isIdentifier(node.left.object) || !t.isStringLiteral(node.left.property)) return;
      const objName = node.left.object.name, key = node.left.property.value;
      const binding = path.scope.getBinding(objName);
      if (!binding || !binding.path.isVariableDeclarator()) return;
      const init = binding.path.node.init;
      if (!init || !t.isObjectExpression(init) || init.properties.length !== 0) return;
      if (!objDefs.has(objName)) objDefs.set(objName, new Map());
      const m = objDefs.get(objName);
      if (!m.has(key)) m.set(key, { valuePath: path.get('right'), assignPath: path });
    }
  });

  // 阶段B：对每个候选对象，检查所有引用均为 MemberExpression objName["k"]（k 已定义），且赋值先于使用
  for (const [objName, props] of objDefs) {
    const binding = traverse.cache?.scope; // unused
  }

  // 由于 traverse 缓存问题，重新走一次作用域：改为在 Program 级别做全局映射会有风险（同名变量不同作用域）
  // 安全做法：在 Pass A 中同时记录 binding，然后在 Pass B 中用 binding.referencePaths 检查
  const candidates = [];
  traverse(ast, {
    VariableDeclarator(path) {
      const node = path.node;
      if (!t.isIdentifier(node.id)) return;
      if (!node.init || !t.isObjectExpression(node.init) || node.init.properties.length !== 0) return;
      const name = node.id.name;
      const binding = path.scope.getBinding(name);
      if (!binding) return;
      // 找出所有 X["k"] = v 的赋值路径
      const assigns = [];
      const reads = [];
      let bad = false;
      for (const ref of binding.referencePaths) {
        const parent = ref.parent;
        if (t.isMemberExpression(parent) && parent.object === ref.node && !parent.computed && false) { bad = true; continue; }
        if (t.isMemberExpression(parent) && parent.object === ref.node) {
          if (t.isStringLiteral(parent.property)) {
            // 是 X["k"]：作为赋值目标还是读取？
            const pp = ref.parentPath.parent;
            if (t.isAssignmentExpression(pp) && pp.left === parent && pp.operator === '=') {
              assigns.push({ ref, key: parent.property.value, assignParentPath: ref.parentPath.parentPath });
            } else {
              reads.push({ ref, key: parent.property.value });
            }
          } else { bad = true; }
        } else { bad = true; }
      }
      if (bad || assigns.length === 0) return;
      candidates.push({ name, binding, assigns, reads });
    }
  });

  for (const cand of candidates) {
    // 每个 key 的最终值：按出现顺序，取「最后一次赋值」发生在读取前的值
    // 简化：要求每个 key 只赋值一次
    const keyCount = new Map();
    for (const a of cand.assigns) keyCount.set(a.key, (keyCount.get(a.key) || 0) + 1);
    let single = true;
    for (const c of keyCount.values()) if (c > 1) single = false;
    if (!single) continue;

    const keyValues = new Map();
    for (const a of cand.assigns) {
      const valNode = a.assignParentPath.node.right;
      keyValues.set(a.key, valNode);
    }
    // 所有 read 的 key 必须有值
    let ok = true;
    for (const r of cand.reads) if (!keyValues.has(r.key)) ok = false;
    if (!ok) continue;

    // 执行内联：读取点替换为值的克隆
    for (const r of cand.reads) {
      const memberExpr = r.ref.parent; // X["k"]
      const valNode = keyValues.get(r.key);
      // 如果父级是 CallExpression 且被调用的值是简单包装函数，直接内联调用体
      r.ref.parentPath.replaceWith(t.cloneNode(valNode));
      inlined++;
    }
    // 删除赋值语句
    for (const a of cand.assigns) {
      const st = a.assignParentPath.parentPath; // ExpressionStatement
      if (st && t.isExpressionStatement(st.node)) st.remove();
    }
    // 删除 var 声明（若无引用）
    const decl = cand.binding.path;
    if (decl && !decl.removed) {
      const referencesLeft = (decl.scope.bindings[cand.name]?.referencePaths || []).length;
      try { decl.remove(); } catch {}
    }
  }
  return inlined;
}

// ---------- Pass 3: 控制流平坦化 ----------
// 模式: while(true){ switch(seq[idx++]){ case '0': ...; continue; ... } } break;
function unflatten(ast) {
  let count = 0;
  traverse(ast, {
    WhileStatement(path) {
      const node = path.node;
      if (!(t.isBooleanLiteral(node.test) && node.test.value === true)) return;
      const body = node.body;
      if (!t.isBlockStatement(body) || body.body.length === 0) return;
      const sw = body.body[0];
      if (!t.isSwitchStatement(sw)) return;
      // 分发变量: sw.discriminant 是 seq[idx++] 形式
      const disc = sw.discriminant;
      let seqName = null, idxName = null;
      if (t.isMemberExpression(disc) && t.isIdentifier(disc.object) && t.isIdentifier(disc.property)
          && !(disc.computed === true && t.isUpdateExpression(disc.property))) {
        // seq[idx++] 情况: object=seq, property=UpdateExpression
      }
      if (t.isMemberExpression(disc) && t.isIdentifier(disc.object) && disc.computed && t.isUpdateExpression(disc.property)) {
        seqName = disc.object.name;
        idxName = disc.property.argument.name;
      } else if (t.isMemberExpression(disc) && t.isIdentifier(disc.object) && !disc.computed) {
        // 单字符变量 a.b 形式的分发（本例可能是 X["k"](i) 调用形式）
      }
      if (!seqName) return;

      // 找 seq 的定义：var seq = 'a|b|c'.split('|')
      const binding = path.scope.getBinding(seqName);
      if (!binding || !binding.path.isVariableDeclarator()) return;
      const init = binding.path.node.init;
      if (!init || !t.isCallExpression(init) || !t.isMemberExpression(init.callee)) return;
      if (!t.isStringLiteral(init.callee.object) || !t.isIdentifier(init.callee.property, { name: 'split' })) return;
      const order = init.callee.object.value.split('|');

      // 按 case 重组
      const cases = new Map();
      for (const c of sw.cases) {
        if (!c.test || !t.isStringLiteral(c.test)) return; // default 或非字面量，放弃
        cases.set(c.test.value, c.consequent);
      }
      const newBody = [];
      for (const step of order) {
        if (step === '') continue;
        const stmts = cases.get(step);
        if (!stmts) return;
        for (const s of stmts) {
          // 去掉尾部的 continue
          if (t.isContinueStatement(s) && !s.label) continue;
          newBody.push(s);
        }
      }
      path.replaceWith(t.blockStatement(newBody));
      count++;
    }
  });
  return count;
}

// ---------- 运行 ----------
foldStrings(ast);
let round = 0;
let total = 0;
while (round < 6) {
  const n = inlineProxies(ast);
  traverse(ast, { StringLiteral(path) {}, BinaryExpression(path) {
    if (path.node.operator === '+' && t.isStringLiteral(path.node.left) && t.isStringLiteral(path.node.right)) {
      path.replaceWith(t.stringLiteral(path.node.left.value + path.node.right.value));
    }
  }});
  const u = unflatten(ast);
  total += n + u;
  if (n + u === 0) break;
  round++;
}
console.log('inline/unflatten ops:', total);

const out = generate(ast, { retainLines: false, comments: false, jsescOption: { minimal: true } }).code;
fs.writeFileSync(process.argv[3] || 'step4_clean.js', out, 'utf8');
console.log('written, len =', out.length, 'lines =', out.split('\n').length);
