# 猿人学题 5 分析：jsjiami v6 壳 + eval 反 hook + 环境敏感魔改 MD5

> 素材：`yuanrenxue/materials/q5/example-1.txt`（161KB 单行，JSON 字符串包裹的混淆 JS，即 jsjiami 壳 eval 出的内层主体）
> 题面特征：请求 `/api/question/5?page=N&m=<毫秒时间戳>&f=<秒归零毫秒时间戳>`；页面 jsjiami v6 壳（`$_aiding/$_zw/$_tb` + for 循环 eval 特殊字符变量）
> 产出：`yuanrenxue/work/example1.pretty.js`（格式化）、`yuanrenxue/work/example1.pool.json`（725 条字符串池）、`yuanrenxue/work/example1.decoded.js`（644 处索引已替换为明文）、`yuanrenxue/work/example1_step1.js / step2.js`（可复用流水线）

---

## 一句话结论

**请求参数 `m` 就是明文毫秒时间戳**（`window._$is = Date.now().toString()`），`f` 是秒级归零的毫秒时间戳（壳层 `$_t1`，经 `$_zw[23]` 读取）；真正的签名在 **cookie `m`** 里 = **环境敏感的魔改 MD5**。

## 分层结构

```
接口响应 data（JSON 字符串，先 json.loads 剥壳）
  → jsjiami.com.v6 外壳（Sources 里断点看到的那段）：
      $_aiding=window; $_tb=[]; $_zw=[]; for(200..~6487) eval('window.XX=$(...)') 环境探测
  → 壳解密并 eval 内层主体 = yuanrenxue/materials/q5/example-1.txt：
      obfuscator.io 三件套：_0x34bd 字符串数组 + 控制流平坦化 + _0x4664b4 VM 调度器(_$qb 操作码数组)
      主体开头：凯撒平移解密(首字符-0x61 定偏移) → split('`') → 725 条字符串池 _$UH
      window/document/navigator 等全局大量别名（_0x4e96b4=window 等）
      结尾：for(i=0..0x320) try{ _0x4664b4(i) }catch{} —— 顺序执行全部操作码
```

## m / f 参数生成链（核心代码在 decoded.js 行 636-648）

```js
function _0x2d5f5b() { return new Date().valueOf(); }        // = Date.now()

if (window['eval'].length != 0x1) {                          // 反hook：原生 eval.length===1
    _$yw = Date.now().toString();                            // 请求参数 m 的值
    document.cookie = 'm=' + hex_md5魔改(_$yw) + '; path=/'; // _$Fe='cookie'
    window['_$is'] = _$yw;                                   // ← 挂载点（grep '_$is' 共4处）
    window['_$pr'].push(hex_md5魔改(_$yw));                  // _$pr = md5 历史数组
}
window['eval']('global');                                    // 浏览器抛 ReferenceError
delete window['_$is']; delete window['_$pr'];                // ← Node 里会执行，浏览器里执行不到！
```

**`eval('global')` 的双向陷阱**（同题 2 套路升级版）：
- 浏览器：`global` 未定义 → 抛错进 catch → delete 不执行 → `_$is` 留在 window 上
- Node 补环境：`global` 存在不抛错 → delete 执行 → `_$is` 被删 → 补环境永远拿不到

MD5 编码链：`_0x474032(x)` 单参 → `_0x37614a(x)` = `_0x499969(_0x41873d(x))` = `rstr2hex(rstr_md5(x))`（Joseph Myers 版，标准初始向量 0x67452301/-0x10325477/-0x67452302/0x10325476）。

另有 `_0x4e96b4['_$qF'] = CryptoJS.enc.Utf8.parse(btoa(_$is).slice(0,16))`（decoded.js:1361）。

## 魔改 MD5：常量是运行时变量（比题 2 的静态魔改更狠）

64 常量表中至少 4 处被运行时状态替换：

| 位置 | 标准值 | 本题 |
|---|---|---|
| FF #1 | `0xd76aa478` | `0x7d60c`（固定魔改） |
| FF #10 | `0xe8c7b756` | `window._$6_`（默认 0x20dc5d57f，catch 分支 0x2421603） |
| GG 轮两处 | — | `window._$tT`、`window._$Jy` |
| GG/HH 交界 | `-0x5b4115bc` 类 | `-0x5b4115bc * b64pad`，`b64pad = $_zw[9].length`（eval 注入，decoded.js:353） |

环境探测结果会改变这些值：`$_z2[0]='Q'` 探测失败 → `$_zw` 被覆写成 13 个数字 → `b64pad=undefined` → 常量 NaN → cookie 全错。**即：被 hook / 补环境不对，签名就是错的，而不是报错。**

## 反调试清单

1. `eval.length != 1`：hook eval 就不生成 m
2. `eval('global')`：浏览器/Node 行为分叉（见上）
3. `$_z2[0]='Q'` / `$_zw` 覆写探测
4. `history.pushState` 100 万次循环（性能干扰，decoded.js 行 345-348）
5. `b64pad` 经 eval 注入取 `$_zw[9].length`（混淆数据依赖）
6. 存在第二层 obfuscator.io RC4 解码器 `_0x1a2c94('0x0','kGWD')`（decoded.js 行 815-821 附近）

## 与题 2 对比

| | 题 2 (yuanxuetang) | 题 5 |
|---|---|---|
| 混淆 | obfuscator.io 全家桶 | jsjiami v6 壳 + obfuscator 内层 |
| 请求 m | cookie 里，`magic_md5(ts)\|ts` | **明文毫秒时间戳**（window._$is） |
| cookie m | 静态魔改 3 常量 | **运行时可变常量**（环境敏感） |
| f 参数 | 无 | 秒归零毫秒时间戳（`$_zw[23]`，壳层 `$_t1`，槽位待运行时确认） |

## 下一步（采集姿势）

1. 抓包确认浏览器实际发的 cookie（是否只 `m=hex`，hex 长度 32 则为 md5）
2. 请求参数直接构造：`m = str(int(time.time()*1000))`、`f = str(int(time.time())*1000)`，先试不带 cookie 能否过
3. 若需 cookie：在浏览器断点实测 `_$6_/_$tT/_$Jy/b64pad` 的实际值，静态代入复刻魔改 MD5；或 Node 补环境（注意 `global` 陷阱：需让 eval('global') 抛错，如删掉 global 或 hook eval 抛错——但 hook eval 又触发反hook……正解是把这段放 vm 里执行）
4. 老规矩：第 5 页 UA 改 `yuanrenxue`、必带 sessionid
