// 步骤2：规范化所有 \xNN 转义的字符串字面量 + 十六进制数字转十进制
const fs = require('fs');
const vm = require('vm');

let data = fs.readFileSync('d:/workspace/project/逆向/work/step1_strings.js', 'utf8');

// 1) 字符串字面量规范化：含 \x 转义的才处理
const strRe = /'(?:[^'\\\r\n]|\\[\s\S])*'|"(?:[^"\\\r\n]|\\[\s\S])*"/g;
data = data.replace(strRe, (m) => {
  if (!m.includes('\\x') && !m.includes('\\u')) return m;
  try {
    const val = vm.runInContext('(' + m + ')', vm.createContext({}));
    return JSON.stringify(val);
  } catch { return m; }
});

// 2) 十六进制数字面量 -> 十进制（仅独立的 0x.. 词法单元）
data = data.replace(/\b0x([0-9a-fA-F]+)\b/g, (m, hex) => String(parseInt(hex, 16)));

fs.writeFileSync('d:/workspace/project/逆向/work/step2_normalized.js', data, 'utf8');
console.log('done, len =', data.length);
