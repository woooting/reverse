// 复刻 window.$_zw[23] 与 window._$is 的生成
//
// 依据：
// 1) 页面初始化脚本（未混淆段）：
//      $_aiding.$_zw.push(new Array());   // [21] 鼠标 x 轨迹数组
//      $_aiding.$_zw.push(new Array());   // [22] 鼠标 y 轨迹数组
//      $_aiding.$_zw.push($_t1);          // [23]
//   断点处两次观测值 1797401291000 / 1797401428000 都是 1000 的整数倍，
//   说明 $_t1 是“整秒精度”的毫秒时间戳，等价于 Date.parse(new Date())。
// 2) vmp.js（eval 内的混淆脚本）：
//      function _0x2d5f5b(){ return new Date().valueOf(); }
//      _$yw = _0x2d5f5b()['toString']();
//      window['_$is'] = _$yw;
//   即完整毫秒精度的当前时间戳字符串（Date.now().toString()）。

// ---- 复刻函数 ----
function genZw23() {
  // 整秒毫秒时间戳（秒后三位为 000）
  return Date.parse(new Date());
  // 等价写法: Math.floor(Date.now() / 1000) * 1000
}

function genIs() {
  // 完整毫秒时间戳字符串
  return new Date().valueOf().toString();
  // 等价写法: Date.now().toString()
}

// ---- 按外部脚本的顺序还原 $_zw 尾部几个槽位 ----
function buildZwTail() {
  const $_zw = new Array(21).fill(undefined); // 0..20 由更早的初始化占位
  $_zw.push(new Array());                     // 21 -> 鼠标 x 轨迹
  $_zw.push(new Array());                     // 22 -> 鼠标 y 轨迹
  $_zw.push(genZw23());                       // 23 -> $_t1 时间戳
  $_zw.push(true);                            // 24 -> true
  $_zw.push(genIs());                         // 25 -> Date.parse(new (Date)()) 类时间戳
  // vmp 脚本里的 window['$_zw'].push(_0xceb4b2) 之后: 26 -> _$UH 字符串表(725项)
  return $_zw;
}

const zw = buildZwTail();
const is = genIs();
console.log('window.$_zw[23] =', zw[23]);
console.log('window._$is     =', JSON.stringify(is));
console.log('is 13-digit     =', /^\d{13}$/.test(is));
console.log('zw23 % 1000     =', zw[23] % 1000);
