// 修正轮转逻辑的系统对比
const fs = require('fs');
const vm = require('vm');

const extracted = fs.readFileSync('verify2_run.js', 'utf8').split('\n--- 自检 ---')[0].split("var ts = 1796709998788")[0];
const sandbox = {};
vm.createContext(sandbox);
vm.runInContext(extracted + '\n this.__fns = { rstr2binl: _0x2ac12d, core: _0x32429f, binl2rstr: _0x1e187f, rstr2hex: _0x4620be };', sandbox);
const F = sandbox.__fns;

function safe_add(x, y) {
  const lsw = (x & 0xFFFF) + (y & 0xFFFF);
  const msw = (x >> 16) + (y >> 16) + (lsw >> 16);
  return (msw << 16) | (lsw & 0xFFFF);
}
function bit_rol(num, cnt) { return (num << cnt) | (num >>> (32 - cnt)); }
function md5_cmn(q, a, b, x, s, t) { return safe_add(bit_rol(safe_add(safe_add(a, q), safe_add(x, t)), s), b); }
const md5_ff = (a, b, c, d, x, s, t) => md5_cmn((b & c) | (~b & d), a, b, x, s, t);
const md5_gg = (a, b, c, d, x, s, t) => md5_cmn((b & d) | (c & ~d), a, b, x, s, t);
const md5_hh = (a, b, c, d, x, s, t) => md5_cmn(b ^ c ^ d, a, b, x, s, t);
const md5_ii = (a, b, c, d, x, s, t) => md5_cmn(c ^ (b | ~d), a, b, x, s, t);

function std_core(x, len) {
  x[len >> 5] |= 0x80 << (len % 32);
  x[14 + ((len + 64) >>> 9 << 4)] = len;
  let st = [1732584193, -271733879, -1732584194, 271733878];
  for (let i = 0; i < x.length; i += 16) {
    const old = [...st];
    const ffT = [[0,7,-680876936],[1,12,-389564586],[2,17,606105819],[3,22,-1044525330],[4,7,-176418897],[5,12,1200080426],[6,17,-1473231341],[7,22,-45705983],[8,7,1770010416],[9,12,-1958414417],[10,17,-42063],[11,22,-1990404162],[12,7,1804603682],[13,12,-40341101],[14,17,-1502882290],[15,22,1236535329]];
    const ggT = [[1,5,-165796510],[6,9,-1069501632],[11,14,643717713],[0,20,-373897302],[5,5,-701558691],[10,9,38016083],[15,14,-660478335],[4,20,-405537848],[9,5,568446438],[14,9,-1019803690],[3,14,-187363961],[8,20,1163531501],[13,5,-1444681467],[2,9,-51403784],[7,14,1735328473],[12,20,-1926607734]];
    const hhT = [[5,4,-378558],[8,11,-2022574463],[11,16,1839030562],[14,23,-35309556],[1,4,-1530992060],[4,11,1272893353],[7,16,-155497632],[10,23,-1094730640],[13,4,681279174],[0,11,-358537222],[3,16,-722521979],[6,23,76029189],[9,4,-640364487],[12,11,-421815835],[15,16,530742520],[2,23,-995338651]];
    const iiT = [[0,6,-198630844],[7,10,1126891415],[14,15,-1416354905],[5,21,-57434055],[12,6,1700485571],[3,10,-1894986606],[10,15,-1051523],[1,21,-2054922799],[8,6,1873313359],[15,10,-30611744],[6,15,-1560198380],[13,21,1309151649],[4,6,-145523070],[11,10,-1120210379],[2,15,718787259],[9,21,-343485441]];
    for (const T of [ffT, ggT, hhT, iiT]) {
      const fn = T === ffT ? md5_ff : T === ggT ? md5_gg : T === hhT ? md5_hh : md5_ii;
      for (const [idx, s, t] of T) {
        const na = fn(st[0], st[1], st[2], st[3], x[i + idx], s, t);
        st = [st[3], na, st[1], st[2]];
      }
    }
    st = st.map((v, k) => safe_add(v, old[k]));
  }
  return st;
}
function std_rstr2binl(s) {
  const output = Array(s.length >> 2).fill(0);
  for (let i = 0; i < s.length * 8; i += 8) output[i >> 5] |= (255 & s.charCodeAt(i / 8)) << i % 32;
  return output;
}
function std_hex(x) {
  const tab = '0123456789abcdef';
  let r = '';
  for (let i = 0; i < x.length * 32; i += 8) r += tab.charAt((x[i >> 5] >>> (i % 32)) & 0xF) + tab.charAt((x[i >> 5] >>> (i % 32 + 4)) & 0xF);
  return r;
}
function std_rstr2binl_fix(s) {
  // 另一种常见写法：不预分配（对象式）
  const output = [];
  for (let i = 0; i < s.length * 8; i += 8) output[i >> 5] = (output[i >> 5] || 0) | (255 & s.charCodeAt(i / 8)) << i % 32;
  return output;
}

const input = '';
const bE = F.rstr2binl(input);
const bS = std_rstr2binl(input);
console.log('rstr2binl:', JSON.stringify(bE), 'vs', JSON.stringify(bS));

const coreE = F.core([...bE], input.length * 8);
const coreS = std_core([...bS], input.length * 8);
console.log('core 提取:', coreE.map(x => (x >>> 0).toString(16)).join(','));
console.log('core 标准:', coreS.map(x => (x >>> 0).toString(16)).join(','));
console.log('hex 提取:', F.rstr2hex(F.binl2rstr(coreE)));
console.log('hex 标准:', std_hex(coreS));
console.log('期望 md5(""): d41d8cd98f00b204e9800998ecf8427e');
