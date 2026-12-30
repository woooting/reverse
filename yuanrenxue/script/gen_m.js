// yuanxuetang cookie m 生成器
// 逻辑：ts(服务端动态嵌入的毫秒时间戳) -> m = magicMd5(String(ts)) + "|" + ts
// magicMd5 = 标准 MD5 魔改 3 个常量（FF#8 / FF#14 / II#63）
//
// 用法：node gen_m.js [时间戳ms]   不传则用当前时间

const crypto = require('crypto');

// ===== 魔改 MD5 实现（基于 Node crypto 的 MD5 无法直接改常量，故纯实现）=====
const T = [];
for (let i = 0; i < 64; i++) {
  // 标准 T[i] = floor(|sin(i+1)| * 2^32) 取 32 位
  T[i] = Math.floor(Math.abs(Math.sin(i + 1)) * 4294967296) >>> 0;
}
// ==== 三处魔改（与还原代码一致）====
T[8] = 1770010416;                    // 原值 1770035416
T[14] = (-1502882290) >>> 0;          // 原值 -1502002290
T[63] = (-343485441) >>> 0;           // 原值 -343485551

const S = [
  7, 12, 17, 22, 7, 12, 17, 22, 7, 12, 17, 22, 7, 12, 17, 22,
  5, 9, 14, 20, 5, 9, 14, 20, 5, 9, 14, 20, 5, 9, 14, 20,
  4, 11, 16, 23, 4, 11, 16, 23, 4, 11, 16, 23, 4, 11, 16, 23,
  6, 10, 15, 21, 6, 10, 15, 21, 6, 10, 15, 21, 6, 10, 15, 21,
];
const IDX = [
  ...[...Array(16).keys()],
  1, 6, 11, 0, 5, 10, 15, 4, 9, 14, 3, 8, 13, 2, 7, 12,
  5, 8, 11, 14, 1, 4, 7, 10, 13, 0, 3, 6, 9, 12, 15, 2,
  0, 7, 14, 5, 12, 3, 10, 1, 8, 15, 6, 13, 4, 11, 2, 9,
];

const rotl = (x, c) => ((x << c) | (x >>> (32 - c))) >>> 0;
const add = (...ns) => ns.reduce((a, b) => (a + b) >>> 0, 0);

function magicMd5(input) {
  const msg = Buffer.from(String(input), 'utf8');
  const ml = msg.length * 8;
  let data = Buffer.concat([msg, Buffer.from([0x80])]);
  while (data.length % 64 !== 56) data = Buffer.concat([data, Buffer.from([0])]);
  const tail = Buffer.alloc(8);
  tail.writeUInt32LE(ml >>> 0, 0);
  tail.writeUInt32LE(Math.floor(ml / 4294967296), 4);
  data = Buffer.concat([data, tail]);

  let h = [0x67452301, 0xefcdab89, 0x98badcfe, 0x10325476];

  for (let off = 0; off < data.length; off += 64) {
    const M = [];
    for (let i = 0; i < 16; i++) M.push(data.readUInt32LE(off + i * 4));
    let [a, b, c, d] = h;
    for (let i = 0; i < 64; i++) {
      let f;
      if (i < 16) f = (b & c) | (~b & d);
      else if (i < 32) f = (d & b) | (~d & c);
      else if (i < 48) f = b ^ c ^ d;
      else f = c ^ (b | ~d);
      const tmp = add(f & 0xffffffff, a, T[i], M[IDX[i]]);
      a = d; d = c; c = b;
      b = add(b, rotl(tmp, S[i]));
    }
    h = [add(h[0], a), add(h[1], b), add(h[2], c), add(h[3], d)];
  }

  const out = Buffer.alloc(16);
  h.forEach((x, i) => out.writeUInt32LE(x >>> 0, i * 4));
  return out.toString('hex');
}

// ===== 生成 cookie m =====
function genM(ts) {
  const s = String(ts);
  return magicMd5(s) + '|' + s;
}

// ===== main =====
if (require.main === module) {
  const ts = process.argv[2] || Date.now();
  const m = genM(ts);
  console.log('ts =', ts);
  console.log('m  =', m);
  console.log('cookie:', 'm=' + m + '; path=/');

  // 自检：抓包样本 ts=1796709998788 应得 f2722a460de6679b57b5c45dcbd51ffa
  const sample = genM('1796709998788');
  console.log('自检(样本):', sample, sample.startsWith('f2722a460de6679b57b5c45dcbd51ffa') ? 'PASS' : 'FAIL');
}

module.exports = { genM, magicMd5 };
