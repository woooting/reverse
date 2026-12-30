const parser = require('./node_modules/@babel/parser');
const traverse = require('./node_modules/@babel/traverse').default;
const fs = require('fs');
const code = fs.readFileSync('../materials/q6/delect.js', 'utf8');
const ast = parser.parse(code, { sourceType: 'script', allowReturnOutsideFunction: true });
let targetPath = null;
traverse(ast, {
  FunctionDeclaration(p) { if (p.node.id && p.node.id.name === 'ne') targetPath = p; }
});
console.log('ne found:', !!targetPath, targetPath && targetPath.node.start);
targetPath.traverse({
  Identifier(idp) {
    if (idp.node.name === 't' && idp.isReferencedIdentifier()) {
      const b = idp.scope.getBinding('t');
      if (b) {
        console.log('ref t @', idp.node.start, '| binding kind:', b.kind, '| declarator start:', b.identifier.start, 'node type:', b.path.type);
        console.log('CTX:', JSON.stringify(code.slice(b.identifier.start - 160, b.identifier.start + 60)));
      } else {
        console.log('ref t @', idp.node.start, '-> no binding (global?)');
      }
    }
  }
});
