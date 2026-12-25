// 通用离线字符串表生成器（自动探测全局名/段尾标记，适配 fullpage/slide 等 obfuscator.io 系文件）
// 用法: node build_string_table.js <混淆js> <输出txt>
const fs = require('fs');

const srcPath = process.argv[2];
const outPath = process.argv[3];
const src = fs.readFileSync(srcPath, 'utf8');

// 1. 探测全局名与段尾标记
const g = src.match(/^(\w+)\.\$_\w+=function/);
if (!g) { console.error('未识别混淆结构'); process.exit(1); }
const GNAME = g[1];
const endMark = `function ${GNAME}(){}`;

// 2. 切出定义段（$_A_ 或 $_AK 开头的字符串解密器到段尾）
const startA = src.indexOf(`${GNAME}.$_A_=function()`);
const startAK = src.indexOf(`${GNAME}.$_AK=function()`);
const start = Math.max(startA, startAK);
const end = src.indexOf(endMark, start);
if (start < 0 || end < 0) { console.error('未找到定义段'); process.exit(1); }
const segment = src.slice(start, end + endMark.length);

// 3. 安全确认：段内不引用宿主对象
const hostRefs = segment.match(/\b(window|document|location|navigator)\b/g);
if (hostRefs) { console.error('段内有宿主引用，中止: ' + hostRefs.join(',')); process.exit(1); }

// 4. eval 段（非严格模式，段尾自带 function G(){} 声明），转发函数自动可用
const decFnName = (segment.match(new RegExp(GNAME.replace(/\$/g, '\\$') + '\\.(\\$_\\w+)=function\\(\\)\\{return typeof ' + GNAME + '\\.\\$_A_')) || [])[1];
eval(segment);
const dec = eval(`${GNAME}.${decFnName}`);

// 5. 自适应遍历
const table = [];
let blank = 0;
for (let i = 0; blank < 64; i++) {
  let v;
  try { v = dec(i); } catch (e) { v = undefined; }
  if (v === undefined) { blank++; continue; }
  blank = 0;
  table[i] = v;
}

fs.writeFileSync(outPath, table.map((v, i) => `${i}:${v == null ? '' : v}`).join('\n') + '\n');

let empty = 0, cn = 0;
for (const v of table) { if (!v) empty++; else if (/[一-鿿]/.test(v)) cn++; }
console.log('[' + srcPath.split(/[\\/]/).pop() + '] 全局=' + GNAME + ' 解密=' + decFnName + ' 表长=' + table.length + ' 空=' + empty + ' 中文=' + cn);
console.log(`已写入 ${outPath}`);
