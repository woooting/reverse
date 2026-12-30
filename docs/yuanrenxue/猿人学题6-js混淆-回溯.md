# 猿人学 题 6：js 混淆 - 回溯（delect.js / jsencrypt + nbits 魔改）

- 页面: https://match.yuanrenxue.cn/match/6
- 接口: `GET /api/question/6?page=&m=&q=`（5 页 × 10 个数字，求和）
- 第 5 页要求 UA 改成 `yuanrenxue`，否则不返回数据
- 提交: 页面 `#answer` 输入框 → `submit()` → `POST /a/6 {answer}`（返回 code 2=通关、1=已做过、0=错误）
- 相关文件: `yuanrenxue/materials/q6/delect.js`（页面 `/static/new_match/question/6/delect.js`）、`yuanrenxue/work/q6_page.html`
- 产出脚本: `yuanrenxue/script/yuanrenxue_q6.py`（纯协议，已跑通）、`yuanrenxue/script/yuanrenxue_q6_cdp.js`（真实 Chrome CDP 对照）

## 页面调用逻辑

```js
window.i = ''
; (function ($) {
  var API = "/api/question/6", TP = 5, PS = 10, p = 1;
  function req(np) {
    p = ...;
    let t = Date.parse(new Date());                       // 整秒的毫秒时间戳
    window.o = window.o ? (window.o = 1) : window.o++     // o 恒为 1
    var d = {"page": p, "m": r(t, window.o), "q": window.i += window.o + '-' + t + "|"};
    $.ajax({url: API, type: "GET", dataType: "json", data: d, ...});
  }
  ui(); req(1);                                            // 页面加载自动请求第 1 页
})(window.jQuery);
```

- `window.o` 初始由 `yuanrenxue/materials/q6/delect.js` 顶部 **AAEncode** 执行 `window.o = 1`；之后 `window.o = window.o ? (window.o = 1) : window.o++` 使它恒为 1。
- `window.i` 在页面加载时为空串，每次 `req()` 前 `window.i += "1-<t>|"` → **q 是累积链**：
  - p1 `1-t1|`
  - p2 `1-t1|1-t2|`
  - p3 `1-t1|1-t2|1-t3|` … 实测（2026-12-18）翻页时链即如此增长。

## r(t, o) 的还原（delect.js）

```js
function z(pwd, time) {
  var n = _n("jsencrypt");
  var g = new n;
  return g.encode(pwd, time);
}
// n.prototype.encode = function(t, e) { var i = e ? e + "|" + t : t; return encodeURIComponent(this.jsencrypt.encrypt(i)) }
```

- 调用: `r(t, window.o)` → `z(pwd=t, time=o)` → `encode(t=pwd, e=time)`
- 明文: `i = time + "|" + pwd` = **`"1|" + 13位整秒毫秒时间戳`**（如 `1|1797558899000`）
- 加密: JSEncrypt 2.3.1，公钥 1024-bit（`MIGfMA0G...`，原 e = 65537），PKCS#1 v1.5 随机非零 PS 填充
- 输出: `encodeURIComponent(base64(密文))`（+ / = → `%2B %2F %3D`；放进 URL query 时再被 jQuery 编码成 `%252B...`）

### 魔改 1：实际加密指数是 32769，而不是公钥里的 65537 ⭐

`encrypt` 模块内的 jsbn `exp`（混淆名 `V`）：

```js
function V(t, e) {
  if (t > 4294967295 || 1 > t) return b.ONE;
  var i = y(), s = y(), n = e.convert(this), r = w(t) - 1;
  for (n.copyTo(i); --r >= 0; )
    if (e.sqrTo(i, s), (t & 1 << r) > 0) e.mulTo(s, n, i);
    else { var o = i; i = s, s = o }
  return e.revert(i)
}
```

`w()` 是 jsbn 的 `nbits`，被改成：

```js
function w(t) {
  if (t === 65537) { t = 60155 } else { t = 60110 }
  var e, i = 1;
  ... // 位长计算
}
```

- 60155 (0xEAFB) 位长 16，而 65537 (0x10001) 真实位长 17 → `r = 15`，`--r>=0` 只处理 15 次（少最高位）
- 实际指数 `= 2^15 + 1 = 32769`（0x8001）→ 密文 = `em^32769 mod N`

验证（自建 1024 位密钥对，真实 Chrome 里跑 JSEncrypt）：

- Chrome 加密出的密文用 `d = 32769^-1 mod lcm(p-1,q-1)` 能解出 PKCS#1 明文；
- 用标准 65537 的逆解出乱码；
- 把 Chrome 加密时的填充块 `em`（在 `b.prototype.modPowInt` 上 hook 截获）交给 Python，`pow(em, 32769, N)` → hex → base64 → encodeURIComponent，与 Chrome 的 `m` **逐字节一致**。

### 魔改 2：环境探测 jsfuck 依赖 `location` ⭐

`encrypt` 模块顶层 `try { var we, ke, xe = [jsfuck...] } catch(e) {}` 是 jsbn 的位宽/乘法器探测（`xe` 对应 `j_lm`），用 `Function(...)` 动态拼代码：

- `Function("return location")()` 多次调用，再拼出 `"0" + unescape(...) + "deadbeefcafe"` 之类取 canary；
- **在 `file://` 源下**拼出的名字变成 `unescaje` → `ReferenceError: unescaje is not defined`，被 catch 吞掉 →
  `we/DB/DM/DV/am` 全部未初始化 → `n.bitLength()` = NaN → `ce(t, (NaN+7)>>3 = 0)` 报
  `console.error("Message too long for RSA")` → `be(null)` 抛错被 `He.prototype.encrypt` 的 catch 吞掉返回 `false`
  → `encodeURIComponent(false)` → **z() 返回字符串 `"false"`**；
- **在 http/https 源下**正常拼出 `unescape` / `escape` / `0xdeadbeefcafe` → jsbn 正常初始化 → 加密正常。

所以调试/沙箱必须用真实 http(s) 页面环境（真实题目域名或本地 http 服务）；在 `file://` 或 Node 默认沙箱里跑会得到假的 `"false"`。

## q 链与风控（真正原因是 PS 填充流）

- 失败响应：`{"0.0": "风控不通过，别匆忙，放慢速度"}`（同一成功会话还会触发 `action: "reload"` 强制刷新）
- 排查过程：
  - 同一 em 下 Python 复算 m 与 Chrome 输出逐字节一致；但用 `os.urandom` 随机 PS 的请求必被拒；
  - 在 Chrome 里连续调 3 次加密、hook `b.prototype.modPowInt` 截获 em 后发现：
    **每次页面加载的 PKCS#1 填充 PS 完全相同**：
    - PS1 = `671244ba3e825e7d…`（110 字节）
    - PS2 = `2b4a23cb39972ed3…`
    - PS3 = `09bf3093c01f9567…` …
  - 原因：JSEncrypt 的随机数来自 ARC4 + mousemove 种子（`ne() -> Re.next()`），
    但 mousemove 回调 `Be` 的条件被改成 `if (this.count >= 256 || Ee >= Me)`（恒 false），
    鼠标坐标不会写入种子数组；`Ae` 恒由固定值填充 → 每次页面加载的“随机”填充流是固定序列，
    按加密次序消耗（每次 110 字节非零 PS，遇到 0 字节会重试跳过）。
  - 服务端会校验解密后的 PKCS#1 PS 是否匹配该固定流相应次序的片段；
    用随机 PS 加密的请求一律判伪造 → “风控不通过”。
- **纯协议解法**（2026-12-18 实跑通过）：按次序使用截获的固定 PS 段（`PS_STREAM`，前 8 段）构造
  `em = 00 02 | PS | 00 | "1|t"` → `pow(em, 32769, N)` → base64 → encodeURIComponent；
  q 单段起逐页累加 `1-t1|`、`1-t1|1-t2|`…；第 5 页 UA=`yuanrenxue`；页间隔 4~5 秒。
- 真实页面请求对照（CDP 2026-12-18 09:54:59 起）：
  - p1 `q=1-1797558899000|`；p2 两段；p3 三段；p4 四段；p5 五段

## 结果（2026-12-18）

| 页 | 数字 | 页和 |
|---|---|---|
| 1 | 743329 875245 161960 545650 128934 733715 661557 357491 112176 451898 | 4771955 |
| 2 | 569576 879084 387328 912642 865451 292615 348664 974856 979231 968110 | 7177557 |
| 3 | 777012 194895 590236 546964 930267 933128 195020 734487 384316 801197 | 6087522 |
| 4 | 341315 403111 882296 449226 701282 302416 588027 827540 967022 733807 | 6196042 |
| 5 | 470147 290844 194187 584427 157133 124438 788091 568604 747588 917276 | 4842735 |

**加和 = 29075811**（共 50 个数）

复现：
- 纯协议：`python yuanrenxue/script/yuanrenxue_q6.py`（约 20 秒，5 页全通，2026-12-18 实测）
- 真实浏览器 CDP：`node yuanrenxue/script/yuanrenxue_q6_cdp.js`（约 40 秒，对照用）
