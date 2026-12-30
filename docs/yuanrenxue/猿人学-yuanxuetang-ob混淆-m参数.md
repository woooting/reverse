# 猿人学 yuanxuetang 题复盘：obfuscator.io 全家桶反混淆 + 魔改 MD5 的 m 参数

> 素材：`yuanrenxue/materials/q2-yuanxuetang/resdata.txt`（接口响应里的 `res.data`，JSON 字符串包裹的混淆 JS，224KB）
> 题面：`yuanrenxue/materials/q2-yuanxuetang/yuanxuetang.html`；每次请求前 JS 把签名种到 cookie（key 为 `m`）
> 产出：`yuanrenxue/script/gen_m.js`（Node 版生成器，含自检）、`yuanrenxue/work/magic_md5.py`（Python 交叉验证版）

---

## 全景图

```
res.data（JSON 字符串，先 json.loads 解一层）
   │
   │  obfuscator.io 混淆：$dbsm_0x38aa 字符串数组 + 0x14c 次旋转
   │  + $dbsm_0x35a0 解码器（atob → decodeURIComponent → RC4，key=第二参数）
   ▼
VM 执行前缀后把 1336 个解码调用求值替换 → 明文字符串
   │  再过：字符串拼接折叠 / 代理对象内联 / 死分支删除 / 控制流平坦化还原
   ▼
可读代码：一套 Joseph Myers 风格 MD5（rstr2binl/core_md5/binl2rstr/rstr2hex）
   │  ⚠ 64 个加法常量中 3 个被篡改（魔改点）
   ▼
入口：_0x3e5b5d( 1796709998788 )        ← 服务端动态嵌入的毫秒时间戳
   │
   ▼
document.cookie = "m" + vendorSub("") + "=" + magicMd5(String(ts)) + "|" + ts + "; path=/"
```

**最终公式**（`ts` 从每次响应的 JS 里取，不能自己编）：

```
m = magic_md5( String(ts) ) + "|" + String(ts)
```

本题样本 `ts=1796709998788`（即抓包时刻 2026-12-08 14:06:38）验证：
`m=f2722a460de6679b57b5c45dcbd51ffa|1796709998788`

---

## 第 1 步：剥 JSON 壳，认清混淆类型

抓包文本整体被一对双引号包裹、`\x` 全是 `\\x` 双转义——**先 `json.loads` 解一层**再分析，否则定位全部错位。

解开后是标准 obfuscator.io 产物，四段式结构（按偏移定位）：

| 段 | 内容 |
|---|---|
| `[0, 53114]` | `$dbsm_0x38aa` 字符串数组（base64+RC4 密文） |
| 旋转 IIFE | `while(--n){push(shift())}` 旋转 `0x14c` 次，夹带伪 cookie 反调试 |
| 解码器 | `$dbsm_0x35a0(idx, key)`：`atob` → `decodeURIComponent` → **RC4**，带 memoize |
| 主代码 | 1336 个解码调用 + 控制流平坦化 + 代理函数 |

**反混淆主轴**：Node `vm` 里执行前三段拿到可用的解码器，正则匹配所有 `$dbsm_0x35a0('..','..')` 调用逐个求值替换成明文字面量。224KB → 110KB，零失败。

## 第 2 步：Babel 三板斧，注意 path 失效坑

字符串解密后剩三层混淆：`"nwS"+"XU"` 拼接、`_0x524394["k"](a,b)` 代理调用、`while(!![]){switch(seq[i++])}` 平坦化。

关键坑（连踩三次）：
1. **traverse 中 `replaceWith` 会让后续 `binding.referencePaths` 全部过期**——表现为"明明满足条件却 0 操作"或 `Container is falsy` 崩溃。解法：每个 Pass 独立 parse/generate（文本进出），替换用「槽位法」直接改 `parent[key][index]`，绕过 path 机制。
2. 死分支里的悬空引用（`wbisrK["vwabr"]` 等未定义对象）会让"整对象只被属性访问"的判定失败——先做死分支删除再内联。
3. 死分支判定：`if (_0x524394["k1"] === _0x524394["k2"])`，数组 308 个 key 全唯一 → 不同 key 恒 false、同 key 恒 true，静态求值即可。

收敛后 110KB → 43KB，MD5 结构完全暴露。

## 第 3 步：认出 MD5，但别信它是标准的

体格特征：初始向量 `1732584193, -271733879, -1732584194, 271733878`、四轮 FF/GG/HH/II、hex 表 `"0123456789abcdef"`、`x[len>>5] |= 128 << len%32` padding——**Joseph Myers 版 hex_md5**。

**验证时翻车**：`md5("")` ≠ `d41d8cd9...`。用脚本把 core_md5 的 64 个 `(轮, 索引, 移位, 常量)` 四元组和真 MD5 表逐项 diff，抓出 **3 个被篡改的常量**：

| 位置 | 魔改值 | 标准值 |
|---|---|---|
| FF 第 9 步 (#8) | `1770010416` | `1770035416` |
| FF 第 15 步 (#14) | `-1502882290` | `-1502002290` |
| II 第 16 步 (#63) | `-343485441` | `-343485551` |

肉眼 diff 几乎不可能发现（数值体格完全一致）。**结论：逆向哈希类签名，必须跑测试向量自检，不能"看起来是 MD5"就当 MD5**。

## 第 4 步：入口链与细节还原

```
_0x3e5b5d( _0x49c5a9() )          // 1796709998788，每次响应动态变化
  └─ document.cookie = "m" + _0x4c5e03() + "=" + _0x3e5c42(ts) + "|" + ts + "; path=/"
```

- `_0x4c5e03()`：反调试函数，浏览器里 `if (global)` 抛 ReferenceError 进 catch 返回 `navigator.vendorSub`——**Chrome 里是空串**，所以 cookie 名就是 `m`（这个 `+` 是伪装噪音）。
- `_0x3e5c42(x)` 单参调用链：`hex_md5` = `_0x4620be(_0x4e4039(x))` = `rstr2hex(rstr_md5(utf8(x)))`。
- `if (qz)` 分支选初始向量：`qz` 在反调试里被赋成 eval 的字节数组（truthy）→ 走标准向量。**若反调试被中途打断（qz undefined）会用 0,0,0,0 向量**——补环境时要注意保持它 truthy。
- 其余全是噪音：`setInterval` 4 秒循环反调试、eval 破坏 console、debugger 死循环、域名/环境检测。

## 采集姿势

已落地 `yuanrenxue/script/yuanrenxue_q2.py`（+ `yuanrenxue/script/magic_md5_q2.py`），实测 5 页全通过，**总和 27427604**。

页面（`yuanrenxue/materials/q2-yuanxuetang/yuanrenxue-js-2.html`）的真实交互流程：

```
GET /api/question/2?page=N&pageSize=10&kw=&m=     (cookie 无有效 m)
  -> {"data": "<混淆JS>"}                          (data 是字符串)
eval(混淆JS) -> 种 cookie m
  -> 原样重发 -> {"data": [数字数组]}
```

脚本要点：
1. `requests.Session` 保持 cookie；首次请求 data 为 str 时进入签名流程；
2. ts 提取：混淆 JS 里的 **`0x` 开头 11 位十六进制字面量**（如 `0x1a25442e0c4`，全文件唯一），换算成毫秒时间戳并做范围校验——每次响应都变，必须现取现算；
3. `m = magic_md5(str(ts)) + '|' + str(ts)` 种进 cookie 后重发；
4. 规矩与题 1 相同：完整浏览器头（referer `/match/2`、x-requested-with）、sessionid、**第 5 页 UA 改 `yuanrenxue`**（该页的签名+重发全程用新 UA）。

与题 1 对比：题 1 是"源码乱码 + eval 内存拼接"藏 MD5，本题是 obfuscator.io 全家桶 + 常量魔改；两题的 m 都是 `hex|时间戳` 结构（题 1 分隔符是全角 `丨`，本题是半角 `|`，且本题时间戳为毫秒不除 1000）。
