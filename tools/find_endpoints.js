// 枚举 decoded.js 中所有 $_HGf 调用点，参数若是字面串则用 hcb 解码出真实路径
const fs = require('fs');
const src = fs.readFileSync(String.raw`D:\workspace\project\逆向\reverse\fullpage.decoded.js`, 'utf8');

const ALPHABET = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789()";
const MASKS = [7274496, 9483264, 19220, 235];
const BITS = 24;

function pick(v, mask) {
  let n = 0;
  for (let r = BITS - 1; r >= 0; r--)
    if ((mask >> r) & 1) n = (n << 1) + ((v >> r) & 1);
  return n;
}
function decodeGroup(chars) {
  let v = 0;
  for (let i = 0; i < chars.length; i++) {
    const six = ALPHABET.indexOf(chars[i]);
    if (six < 0) return null;
    const bits = six.toString(2).padStart(6, '0');
    let idx = 0;
    for (let r = BITS - 1; r >= 0; r--) {
      if ((MASKS[i] >> r) & 1) {
        if (bits[idx] === '1') v |= 1 << r;
        idx++;
      }
    }
  }
  const nbytes = { 4: 3, 3: 2, 2: 1 }[chars.length];
  const b = Buffer.from([v >> 16, (v >> 8) & 255, v & 255]);
  return b.slice(0, nbytes);
}
function decodeHcb(s) {
  const body = s.replace(/\.+$/, '');
  const tail = body.length % 4;
  const out = [];
  for (let k = 0; k < body.length - tail; k += 4) out.push(decodeGroup(body.slice(k, k + 4)));
  if (tail) out.push(decodeGroup(body.slice(body.length - tail)));
  return Buffer.concat(out).toString('latin1');
}

let i = -1;
while ((i = src.indexOf('$_HGf', i + 1)) > -1) {
  const argStart = src.indexOf('(', i);
  if (argStart < 0 || argStart - i > 10) continue;
  const arg = src.slice(argStart + 1, src.indexOf(')', argStart));
  let decoded = '';
  if (/^"[^"]*"$/.test(arg)) decoded = decodeHcb(arg.slice(1, -1));
  console.log('@' + i, arg.slice(0, 50), '=>', decoded ? JSON.stringify(decoded) : '(非字面串)');
}
