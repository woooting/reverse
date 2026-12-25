# 雪球极验逆向进度（纯协议路线）

> 日期：2026-12-18（第 3 次更新：**w-A 已破解并闭环验证**，Python 复现器就绪）
> 路线：**方案 B — 纯协议**（全程 curl_cffi，不依赖浏览器跑 SDK）
> 目标：纯协议复现雪球手机号+密码登录的极验验证码全链路

## 一、大目标拆解

纯协议 = 每个请求都由代码直接构造。链路上字段分两类：

| 请求 | 拿来的（上游响应/固定值） | 算出来的（需逆向） | 状态 |
|---|---|---|---|
| 雪球 `gee_test/get` | 全部（t=时间戳） | — | ✅ 已复现（curl_cffi chrome152） |
| 极验 `get.php` | gt、challenge | **w-A** | ✅ **纯协议已打通**（2026-12-18 实测 `status=success`） |
| 极验 `gettype.php` | gt | — | ✅ 纯协议 200（type=fullpage） |
| 极验 `ajax.php` #1 | gt、challenge | **w-B** | ✅ **纯协议已打通**（`result=slide`，公式见二点六节） |
| 极验 `get.php` 拉图 | 全部 | — | ✅ 纯协议已打通（bg/slice/ypos/新 challenge 到手） |
| 极验 `ajax.php` #2 | gt、challenge+bi | **w-C**（含轨迹） | ⏳ 待补抓 |
| 雪球登录提交 | 待确认 | seccode 拼接等 | ⏳ 待反混淆雪球 JS |

**核心推理结论**：w 的外部输入只有 `gt` + `challenge`（来自雪球响应），密钥材料 100% 来自 SDK 内部（随机 AES key + JS 内置 RSA 公钥）。challenge 一次性 ⇒ w 不可缓存、每次现场生成。

## 二、w-A 实测结构（✅ 已确认，公式见二点五节）

断点 `$_FHo` 时从 `this.$_FIw.src` 取到成品 w-A 样本，总长 1472，两段式：

```
├────────── 第一段：1216 字符 ──────────┤├── 第二段：256 字符 ──┤
hcb 编码（选位重组，字母表尾 () 填充 .）  纯小写 hex
解码后 912 字节 = 57 个 AES 块            = 128 字节 RSA 密文
（AES-CBC 加密的明文 JSON）               （RSA-1024 加密的 aeskey）
```

- 分界点坑：最后一个 `)` 之后还有一个非 hex 字符 `r`（0-based 1215），纯 hex 从 1216 开始
- **两段语义曾推断颠倒**（旧记录以为第一段是 RSA），静态分析 `w = i + r` 实锤修正
- 长度互证：912B/3×4 = 1216 ✓；RSA 128B → 256 hex ✓；闭环节奏见二点五

## 二点五、✅ w-A 生成公式已破解（2026-12-18 静态分析，全部代码实锤）

**总装函数 `$_BGGo`**（原头号嫌疑，实锤就是 w-A 车间）：

```
w = hcb( AES密文 ) + hex( RSA(aeskey) )
```

| 环节 | 结论（代码依据） |
|---|---|
| aeskey | `te()`：`(65536*(1+Math.random())|0).toString(16).substring(1)` ×4 = **16 个随机 hex 字符**，Math.random 现生成 |
| AES | CryptoJS 改名版 `encrypt1`（`t["AES"]=g["$_CIQ"](O)` 实锤）。**AES-128-CBC**：key = aeskey 的 **Utf8 字节**（16B）；IV = `"0000000000000000"` 的 Utf8 字节 = **16 × 0x30（字符'0'），不是全零**！密文取 `ciphertext.words` 逐字节出数组 |
| RSA | jsbn 改名版（`E` 类，构造时 `setPublic` 写死公钥）：PKCS#1 v1.5（`t<e.length+11` 报错特征），n=`00C1E3...80BAB81`（1024bit，259 hex 含 00 前缀），e=`0x10001`，输出 hex；**`while(256!==t.length)` 换 key 重试**——保证密文恰 128 字节满格 |
| 编码 hcb（`$_HCB`）| **非标准 base64——选位重组**：24bit 按 4 掩码 `[7274496, 9483264, 19220, 235]` 从高位到低位各挑 6 位重组（恰好 24 位全覆盖零重叠，无损可逆）；字母表 `ABC...xyz0123456789()`（`+/`→`()`）；**填充字符是 `.` 不是 `=`**（`$_GBn`） |

**实测长度互证**：明文 JSON ≈900B → AES 密文 912B → 912/3×4=**1216 字符**第一段 ✓；RSA 128B → **256 hex** 第二段 ✓。

**重要修正**：之前推断"第一段=RSA、第二段=AES"**方向反了**。实际 `w = i + r`，i=hcb(AES密文) 在前，r=hex(RSA(key)) 在后。

**✅ 闭环验证（2026-12-18 断点实测）**：断点抓取 `$_BGGo` 帧的 aeskey（`2f3ff37dcb580b82`，两次断点未变——`$_CCHP` 有缓存）+ 明文 `$_EJN` + 局部变量 `i`/`r`。本地用公式正向生成 i 与实测 **前 1196/1216 字符逐字节一致**（尾部差异 = 两次断点的 `i` 指纹字段长度浮动，密文主体 56 块全对）。hcb 编解码往返自测通过（912/911/910/1/2/3/100B）。**w-A 生成公式 100% 破解并验证。**

**明文 `$_EJN` 字段全集（断点实抓，键序即此）**：`gt, challenge, offline:false, new_captcha:true, product:"bind", width:"300px", bg_color:"#fff", protocol:"https://", type:"fullpage", static_servers[2], click/beeline/voice/fullpage/slide/geetest(各JS路径), aspect_radio{slide:103,click:128,voice:128,beeline:50}, cc:20, ww:true, i:"−1!!−1!!…×74段"`——`i` 是环境指纹（`$_BJCe.$_BIBC()`），格式 `!!` 分隔、浏览器全拒时 74 个 `-1`；纯协议需研究其构造。

其他线索：`p["$_HGf"]` 是路径解码器（输入串按 `.` 填充后走 `$_HFz` hcb 解码），端点地图：`"fFtZ0VaY4Gg"`→`/get.php`、`"fEkexGxOwUyY"`→`/ajax.php`、`"fGpZzVnYeGgcwQ"`→`/reset.php`。

## 二点六、✅ w-B 已破解并纯协议打通（2026-12-18）

**生成函数 `$_CDIJ`（发包）+ `$_CDJC`（拼明文）**，与 w-A 结构**不同**：

```
w-B = hcb( AES-128-CBC(明文r, w-A的aeskey, IV=16×0x30) )     ← 纯 AES 段，无 RSA！
```

- **无 RSA 段**：`encrypt(r, $_CCHP())` 无参调 key → 复用 w-A 的会话 aeskey（服务器从 w-A 的 RSA 段解得后沿用）。带 RSA 段反而报 `error_03 param decrypt error`
- 明文 r = `{"` + 13 字段串 + `"captcha_token":"<djb2嵌套>","tsfq":"xovrayel"}`，字段：
  `lang, type:"fullpage", tt(指纹×c/s二次多项式插入变换), light, s=md5(hcb(ghu(t))), h=md5(hcb(ghu(n))), hh=md5(n), hi=md5(指纹), vip_order, ct, ep, passtime(毫秒), rp=md5(gt+challenge+passtime)`
- **`H` = 标准 MD5**（AddUnsigned/RotateLeft/F/G 特征实锤）；captcha_token 用 **djb2**（`h=h*33+c`，清 bit31）
- **偷懒明文实测可用**：`tt:-1`、s/h/hh=md5("")、hi=md5(74个-1)、rp 真算、captcha_token 随缘——ajax.php 照样 `result=slide`
- **拉图**（`get.php?is_next=true&type=slide3`）无 w，返回 bg/fullbg/slice 路径、ypos、**新 challenge（尾部追加 2 字符校验位）**

**终局情报（`$_CEBx` 响应处理，白捡）**：验证通过后
`geetest_validate = validate.split("|")[0]`、`geetest_seccode = validate + "|jordan"`、`geetest_challenge = 会话challenge`——雪球提交三件套拼接规则已到手。

## 三、调用栈与定位

JSONP 载体（`Sec-Fetch-Dest: script`）⇒ **XHR 断点无效**，改走 Network → Initiator。

Initiator 栈故事线（从下往上）：

```
雪球 home.js → initGeetest (main.js) → gettype.php JSONP 回调
→ 动态加载 fullpage.9.2.0-guwyxh.js → 入口 $
→ et → Ze → $_HIY → $_BJEe → $_BGGo → j → ... → $_FHo（点火）
```

- **w 生成代码在 fullpage.js 的 `$ → $_FHo` 之间**，重点嫌疑：`$_BGGo` / `$_BJEe` / `$_HIY`
  —— ✅ 已实锤 `$_BGGo` 为 w-A 总装（调用 encrypt1 + 拼接 `w: i+r` + 发 get.php）
- `$_FHo` 已还原：`e.$_FIw.appendChild(this.$_FIw); return this;`
  —— 把 script 元素挂进 HEAD（JSONP 最后点火），断点确认 `this.$_FIw` = SCRIPT 元素，src 即含 w 的完整 URL

异步栈读法（沉淀）：
- 上=新（被调者），下=旧（调用者）；时间顺序从下往上读
- 无文件名的行（`setTimeout` / `Promise.then` / `script` / `PendingScript`）是异步拼接接缝，跳过
- 只扫锚点：栈顶（干活的）、文件名切换处（模块边界）、认识的入口名（initGeetest）

## 四、混淆分析

obfuscator.io 系三件套：
1. **字符串加密**：所有真实字符串变成 `Vwtrj.$_CV(索引)` 调用，`Vwtrj` 为全局对象
2. **控制流平坦化**：for + switch 状态机
3. **标识符变换 + 属性名 Unicode 转义**：变量名明文（3115 个 `$_xxx`），属性名转义（215 个，如 `"$_FHo"` = `$_FHo`）

已验证的解密调用：

```javascript
Vwtrj.$_CV(439)   // → '$_FIw'
Vwtrj.$_CV(661)   // → 'appendChild'
```

**✅ 字符串映射表已完成（2026-12-18，离线生成，不再依赖 Console）**

`$_CV` 算法已完全逆向：`decodeURI(DATA)` 得到字节流，与 key `'MT]52k'` 循环 XOR，按 `^` 分割成表，`$_CV(i)` 裸取 `table[i]`（无偏移、无第二参数）。Console 方案报废：`Vwtrj` 只在 fullpage.js 加载后存在，刷新/未触发验证码时调用全抛错被 try/catch 吞掉，结果全是 undefined。数据本来就在本地文件里，离线解密一劳永逸。

| 产出 | 说明 |
|---|---|
| `string_table.txt` | 1400 条（0~1399，比 Console 方案预期多 200），锚点 439/661 双验证通过 |
| `tools/build_string_table.js` | 离线解密器：切出文件头 Vwtrj 四定义段（纯计算，无宿主对象引用）eval 后全量导出 |
| `tools/deobfuscate.js` | 全文翻译器：别名传播（`=Vwtrj.$_CV` + `['x'].concat(别名)[1]` 烟雾链，共 1189 个别名）→ 还原 4801 处调用 → 白名单解码 6879 处 `\u` 转义，产物通过 `new Function` 语法校验 |
| `fullpage.decoded.js` | 明文版源码，可直接 grep 阅读 |

**明文版首批战果**（w-A 攻坚的直接抓手）：

- RSA 公钥全文：`setPublic("00C1E3934D1614465B33053E7F48EE4EC87B14B95EF88947713D25EECBFF7E74C7...80BAB81","10001")` —— 1024 位 n + e=65537，jsbn 系实现（`convert`/`modPowInt` 特征）
- CryptoJS AES 模块原样现形（`_["AES"]=g["extend"]`，S-box/Rcon 完整）
- w 拼接点：`n["host"]+"/iframe.1.0.5.html?w="+n["w"]+"&mid="+r` —— w 挂在对象属性 `n.w` 上，可回溯生成方
- 字符串表内的高价值索引：`64:AES`、`8:encryptBlock`、`1136:encrypt1`、`1151:ww`、`891:w`、`1169:validate`、`315:challenge`、`379:gt`

读混淆代码心法：**先删烟雾**（concat/shift/重复取值的死代码注入），再查表翻译字符串索引。

## 五、踩坑记录（都有通用价值）

（w-C 攻坚新增，2026-12-18）
15. **三元运算符移植写反**：JS `t += r<26 ? 26 : 0` 被写成 Python `t += 0 if r<26 else 26`——Ut 乱序表整表上下半区互换；因差分识图对行列错位不敏感（两张图同样错位，差分抵消）而漏网，靠浏览器 Scope 截图实测 Ut 值抓出
16. **控制流矩阵是烟雾弹**：断点 Scope 里 18×18 自引用数组（JSON.stringify 循环引用报错）看着像核心数据，实为 `lACSb.$_DN()` 控制流矩阵本身（元素自指是反调试设计）——判断依据：读同字节偏移的本地源码确认现场是 `new ft(r,t)` 事件包装构造
17. **粘贴长串必变形**：聊天传输 371 字符 fd 串两次各丢 2 字符——取证必须带 `len` 字段分段 copy，程序端拼装校验；原始数组（无编码）比编码串更保真
18. **断点 Console 不能 var 声明与作用域撞名的变量**：`var f` 报 EvalError——用无声明链式调用代替
19. **w-C 的 c/s 必须用拉图响应的新值**：get.php 下发的 c/s 是 w-B 用的；BBEl 错 c/s 导致 5 连 forbidden（结构全对但内容校验不过）
20. **passtime 畸变是调试常态**：按住滑块停 31 分钟，passtime=1901413ms 照样能通过——极验对 passtime 上限极宽容，但正常伪造仍应 600-3000ms
21. **人类轨迹的时长靠停顿堆**：均匀 dt 会 forbidden；~9% 概率 80-400ms 停顿 + 主体 0-5ms 步进才是人味
22. **首点机关**：轨迹首点必然是负的大偏移（按下点相对拼图原点 ≈[-61,-25,0]），差分首段是正大数——伪造时漏掉这个形状会被识别
23. **性能数据要自洽**：ep.tm 是 performance.timing 21 字段快照（a-u），navigationStart 是绝对毫秒时间戳量级，且要早于请求时刻几秒

| 坑 | 现象 | 真相 / 教训 |
|---|---|---|
| XHR 断点打不住 get.php | 断点不触发 | JSONP 走 script 标签，不是 XHR；先用 `Sec-Fetch-Dest` 确认载体再选断点类型 |
| Network 看不到极验请求 | 列表为空 | JSONP 归类为 JS 类型，过滤器停在 Fetch/XHR 会隐藏；选 All + Filter 搜关键字 |
| 本地 grep 搜不到 `$_FHo` | 0 匹配 | 属性名是 Unicode 转义 `$...`；DevTools 搜索会自动解码所以能搜到。搜转义形式即可命中 |
| `JSON.stringify(table)` 返回 undefined | 表明明有 1200 条 | 页面刷新后 `let table` 丢失，当前 `table` 解析到别的原生函数；`stringify(函数)===undefined` 是原生行为。**假说三连败后的破案：先看变量本尊** |
| Console 数据莫名消失 | 变量 not defined / 变了 | Console 变量活不过页面刷新；**数据当场 `copy()` 落盘** |
| grep count 全是 1 | 统计失真 | 单行压缩文件，count 数的是行数不是次数；用 `grep -o ... \| wc -l` |
| 肉眼判 hex 起点 | 分界点错一位 | `r` 不是 hex 字符（hex 只有 [0-9a-f]）；**人眼会骗你，字符集校验不会** |
| Console 批量解密全 undefined | `$_CV(i)` 全部取不到值 | `Vwtrj` 只在 fullpage.js 加载后存在，刷新/未触发验证码即不存在，异常被 try/catch 吞掉；**能离线解的数据别去浏览器赌生命周期** |
| `\u` 转义盲解码后语法崩 | 正则/字符串字面量被终结 | 换行/引号/反斜杠等解码后直接破坏字面量；**白名单解码 + `new Function` 语法校验** |
| 主页面 hook `JSON.stringify` 拦不到极验 | 只打得出 main.js 的调用 | 极验 UI 跑在 **iframe** 里，跨 realm 的 JSON 是不同对象；**hook 打不穿 realm，断点天然在正确上下文** |
| 断点帧里 `this.$_FIw.src` 报 undefined | `VM317272:1 TypeError` | Console 命令跑在 VM 临时上下文，`this` 已非断点帧；**直接取局部变量（如 `i`、`r`、`t`）更稳** |
| 解密 w 第一段得乱码 | key 正确却解不开 | 编码不是"标准 base64+字符替换"而是**选位重组**（4 掩码）；假设翻车时回到源码重读 `$_HCB` |
| 手算掩码位重叠 | 差点误判编码有损 | 9483264 心算成 0x90C000（实为 0x90B400）；**位运算交给代码，人脑不做十六进制** |
| Playwright headless 打不开雪球登录页 | 空壳页 + HTTP 567 | 雪球风控识别自动化环境；动态数据用真浏览器断点抓更可靠 |

## 二点七、🔍 w-C 静态逆向（2026-12-18，结构已 90% 明朗）

**宿主**：`slide.7.9.3.js`（不在 fullpage.js）——反混淆管线已泛化（自动探测全局名/转发函数/key），`slide_string_table.txt`（1100 条）+ `slide.decoded.js` 已产出。

**实测样本结构**（成功样本，响应含 validate）：
```
GET ajax.php?gt=&challenge=<拉图带校验位版>&lang=zh-cn&$_BCm=0&client_type=web&w=<1472>
w-C = hcb(AES 912B) + hex(RSA 256) —— 与 w-A 同构，带 RSA 段 ⇒ 强制换新 key
响应：{"success":1,"validate":"<32hex>","score":"1"}
```

**明文结构**（`$_CCBb`）：`{"lang","userresponse":H(距离,challenge),"passtime","imgload","aa":BBEl(轨迹,c,s),"ep"}`

| 组件 | 状态 | 结论 |
|---|---|---|
| `H`（userresponse） | ✅ 完整逆向 | challenge 尾 2 字符 36 进制 → n（如 "8q"→314）；`a=round(缺口x)+n`；challenge 去尾去重字符轮分 5 桶（面值 1/2/5/10/50），从大到小贪心随机选字符拼 a——可逆，服务器同法解码校验 |
| `aa`（轨迹编码） | ✅ 算法到手 | `$_BBEl(t,c,s)` = 与 w-B 的 tt **同款**二次多项式插入变换（`c[0]·x²+c[2]·x+c[4] % len` 逐字节插 s 串字符）；t = 轨迹序列化串（`$_FDd` 格式待确认） |
| 轨迹点格式 | ✅ | mouseup 时 push `[round(x), round(y), 相对ms]` 三元组 |
| `$_BCm` 参数 | ✅ | `$_DHz={"$_BCm": 移动端?3:0}`，pt 的马甲 |
| 乱序图还原 | ✅ 白捡 | 52 块 `putImageData` 重排（`Ut[i]%26*12+1` 取块）——识图前先还原 |
| 缺口距离微调 | 🔍 | `$_BBFd`: `t+(c[1]·n²+c[3]·n+c[5])%50`（偶数位系数，用途待定） |
| `ep`/`imgload`/`$_FDd` 序列化 | ✅ | 2026-12-18 浏览器断点实测全部闭环（见二点八节） |

## 二点八、✅ w-C 纯协议打通（2026-12-18，validate 已到手）

**成果**：`wc_try.py` 一键全链路，第 3 轮返回 `{"success":1,"validate":"8b745b16b27e7e0f55775a88e2b0cc43","score":"1"}`（5 轮 1 过，风控随机抖动，重试即得）。

**动态取证手段**（Event Listener Breakpoints pointerup → F10/F11 走进 `$_CGIy`）一次性抓全：
`u=123`（距离）、`scale=0.995`、`ciaf=523.8`（按下基准 X）、完整 `$_FDd()` 编码串（371 字符）。

**破译的完整轨迹编码**（`$_FDd`，业界三段式）：
```
绝对轨迹 [[x,y,t],...]（x=相对按下点位移，y=按下Y-当前Y 向上为正，t=performance.now 差）
→ 差分 [dx,dy,dt]（全零跳过；dx=dy=0 时只累计 dt 到下一点）
→ [dx,dy] 命中字典 [[1,0],[2,0],[1,-1],[1,1],[0,1],[0,-1],[3,0],[2,-1],[2,1]]
   → y 段输出单字符 "stuvwxyz~"[n]（x 段不输出！）
→ 未命中：65 字符表 "()*,-./0123456789:?@A-Z_abca-r" 数值编码
   （负数 "!" 前缀，|t|≥65 "$"+高位两字符，高位封顶 64）
→ 拼接：x串 + "!!" + y串 + "!!" + t串
```

**轨迹数组的机关**：首点 = `[拼图left/scale - 按下X, 拼图top偏移 - 按下Y, 0]`（视口系，实测 ≈[-61,-25,0]），第二点 `[0,0,0]`，之后 move 点是**相对按下点的累计位移**，松手点 `[位移, y, passtime]`——差分首段必然是 `[+61,+25,0]` 大数，伪造时必须模拟。

**w-C 明文全貌**（`$_CCBb` 实证，字段序）：
```json
{"lang":"zh-cn","userresponse":H(u, ch2),"passtime":ms,"imgload":ms,
 "aa":BBEl(FDd(), 拉图c, 拉图s),
 "ep":{"v":"7.9.3","$_BIT":false,"me":true,
       "tm":{"a":navigationStart,...,"u":loadEventEnd},  ← 21字段 performance.timing 快照
       "td":-1},
 "rp":md5(gt + ch2[:32] + passtime)}   ← 之前漏了 rp！
```

**距离公式**：`u = parseInt(松手clientX/scale - 按下clientX/scale)` ≈ `gap_x - 5`（k=5 = 拼图初始偏移，浏览器实测校准：缺口128 - 人手拖123）。

**forbidden → success 的三处关键修正**：
1. ★ **BBEl 必须用拉图响应下发的新 c/s**（错用 get.php 的旧 c/s 是 5 连 forbidden 的真凶）
2. 明文补 `rp` 字段 + `ep.tm` 用 21 字段 timing 对象（硬编码 `""` 是错的）
3. 轨迹节奏：人类时长靠**停顿**堆（~9% 概率 80-400ms 停顿），不是均匀慢；点步进 1-2px、dt 主体 0-5ms

**产出**：`gen_wc.py`（Ut/识图/H/轨迹编解码/拟人生成器，全部实测校准）、`wc_try.py`（一键全链路）。

## 二点九、✅ encryptData 静态结构全破译（2026-12-18，main.fe9657b7e1.js）

**源码已下载**：`main.fe9657b7e1.js`（1.2MB，来自 `assets.imedao.com/ugc/js/`——首页 HTML 里挖出的真实 CDN 路径；xueqiu.com/assets/ 是 404）。

**加密体系 = 国密全家桶**（`f.sm4` / `r.sm2` / `r.sm3`，sm-crypto 系封装 @991742）：

```javascript
defaultKey = "0123456789abcdeffedcba9876543210"   // ★ 写死的 SM4 128-bit key
// sm4 = {encrypt:(e,t,n)=>l(e,t,1,n), decrypt:(e,t,n)=>l(e,t,0,n)}  ← n=IV?待确认模式
```

**登录明文**（@233200-235830 密码登录分支，字段按源码序）：
```json
{"remember_me": true,
 "xq_geetest": "<gee_test/get 响应的 xq_geetest 字段>",
 "username": "<手机号>", "password": "<明文密码>",
 "geetest_challenge/validate/seccode": "<极验SDK getValidate() 返回，顶层展开>",
 "sid": "<device_id>",
 "secret": "<协商密钥>", "ee2eDid": "<device_id>"}
```
`encryptData = sm4.encrypt(JSON.stringify(明文), defaultKey)`；**响应 `e.data` 用 `secret` 解密**（对称校验）。

**device_id/secret 协商**（@312394，48h 有效期，localStorage.DEVICE_INFO/expires_time 均用 defaultKey 加密存储）：
```
1. 前端：SM2.generateKeyPairHex() → {publicKey, privateKey}
2. GET /snb/provider/public_key?publicKey=<前端公钥>&ee2e_did=<旧did|空>
   → 响应 data = {client_id(=device_id), public_key(服务端SM2公钥)}
3. shared = ECDHSM2(前端privateKey, 服务端public_key)
   secret = SM3(shared).slice(0, 32)   ← hex 字符串截前 32 字符
4. 存 DEVICE_INFO = sm4({device_id, secret}, defaultKey)
```

## 二点十、🏆 合龙成功（2026-12-18，全链路收官）

**`xq_login.py` 一键跑通**：协商 → w-A/B/C（重试至 validate）→ encryptData → POST login。

```
登录响应 200: {"data":null,"error_code":20082,"error_description":"用户名或密码错误"}
```

**"用户名或密码错误" = 加密链路全对的铁证**（假账号）：服务器解密了 encryptData、接受了 secret、**通过了极验三件套校验**，最后才在账号库一步拒绝。换真实账号密码即得 Set-Cookie 登录态（按约定未用真账号验证）。

**Python 复现要点（全部实测验证）**：
- `gmssl` 库（pip）：`CryptSM4.crypt_cbc(iv, data)` 一把梭（自带 pkcs7；ECB 手动链 CBC 会双重填充踩坑）
- SM2 ECDH：`CryptSM2._kg(int(priv,16), pub[2:])`——**公钥必须去 04 前缀**，返回 x||y 128 hex
- `secret = sm3_hex((x||y).encode())[:32]`——对 **hex 字符串的 UTF-8 字节**哈希（不是解码后）
- 接口域名：**`/snb/*` 走 www.xueqiu.com**（api.xueqiu.com 有阿里 WAF 拦纯协议请求，403+antidom.js）
- 协商接口：`GET www.xueqiu.com/snb/provider/public_key?publicKey=<04..130hex>&ee2e_did=`（公钥无效会返回 result_code=900003"密钥协商异常"——接口连通性测试技巧）
- POST body：`{"encryptData": "<hex>"}` JSON 体即可
- 明文 937 字符 → encryptData 1888 hex；错误响应 data=null（成功响应才有加密 data，用 secret 解密）

**终验（用户真实账号）**：`login_success:true` + `access_token`(40hex，即 xq_a_token 的值) + `refresh_token` + `uid` + JWT `id_token`——响应加密 data 被 secret 成功解密。`xq_verify_login.py` A/B 对照：access_token 种成 cookie 后行情接口 200 拿到实时数据，不带 cookie 同接口 400 "请重新登录"——**登录态有效，项目全链路验收通过**。

**Set-Cookie 机制确认**（完整响应头实测）：login 接口响应头种 `remember=1`、`xq_a_token=<与 access_token 同值>`、`xqat=<同值>`（domain=.xueqiu.com，httponly，有效期至次年 1 月）——即 access_token 就是 xq_a_token 本体，浏览器登录态与服务端 Set-Cookie 双轨一致；纯协议侧手动种 cookie = 复刻服务器行为。

**雪球终局情报（用户抓包）**：`POST /snb/provider/login` body 只有一个 `encryptData=<4KB hex>`——账号密码+三件套+xq_geetest 全部打包加密（**雪球自有加密，在 main.fe9657b7e1.js，待逆向**）；响应 200 时 Set-Cookie 换全套登录态（验收标准）；响应体也是加密 hex。

1. ~~映射表~~ ✅ / ~~w-A~~ ✅ / ~~w-B~~ ✅ / ~~拉图~~ ✅ / ~~w-C~~ ✅（二点八节）/ ~~encryptData~~ ✅ / **~~合龙登录~~ ✅**（二点十节：假账号验证全链路，error 20082=密码错而非链路错）
2. **项目技术目标全部达成**——真账号密码 → Set-Cookie 登录态（按约定未用真账号）
3. 可选优化（非必需）：w-C 成功率 ~30%（3 轮内过，重试即得）；`$_DD()` 21×7 矩阵展开（学术遗留）

经验：极验接口零 cookie 要求；雪球 `gee_test/get` 需登录 cookie；w-B 明文的服务器校验极松（结构合法即可）；同一 challenge 可连打 get.php→ajax.php→拉图。

遗留难点：`Vwtrj.$_DD()[i][j]` 控制流表（`$_BS(21,7)` 生成的 21×7 置换矩阵）未解，switch 的 case 标签仍是数字形式；读 decoded.js 时跳过 case 标签看 case 体即可，需要精确控制流时再写脚本展开。

## 七、文件清单

| 文件 | 说明 |
|---|---|
| `xueqiu_gee_test_get.py` | 雪球 gee_test/get 复现脚本（curl_cffi, impersonate=chrome152） |
| `xueqiu_geetest_login_flow.md` | 完整抓包链路梳理（w-A/B/C 出现位置、极验 3 判定） |
| `slide.7.9.3.js` | 极验滑块源码（240KB，w-C 宿主；全局名 lACSb、key VyM6vJ） |
| `slide_string_table.txt` / `slide.decoded.js` | ✅ slide 的字符串表（1100 条）与明文版 |
| `fullpage.9.2.0-guwyxh.js` | 极验 fullpage 源码（297KB 单行混淆；属性名 Unicode 转义，与浏览器执行同构建） |
| `string_table.txt` | ✅ 字符串索引映射表（1400 条，离线生成） |
| `fullpage.decoded.js` | ✅ 明文版源码（字符串/属性名已还原，语法校验通过，主分析对象） |
| `gen_w.py` | ✅ **w-A 正式复现器**：明文→AES→hcb 编码→RSA→w；含解码器（往返自测通过） |
| `verify_w.py` | ✅ 闭环验证器：断点数据正向比对（1196/1216 字符一致） |
| `geetest_protocol_try.py` | ✅ **纯协议全链路（至拉图）**：雪球→gettype→w-A→w-B→图，一键贯通 |
| `gen_wc.py` | ✅ **w-C 组件库**（全部实测校准）：Ut 乱序表（+26 修正版）/unscramble 还原/差分识图/H 编码/BBEl/轨迹三段式编码+解码器/拟人生成器 |
| `wc_try.py` | ✅ **w-C 全流程**：全链路→拉图识图→轨迹→w-C→validate（2026-12-18 打通） |
| `main.fe9657b7e1.js` | ✅ 雪球登录主 JS（1.2MB，encryptData 宿主；SM2/SM3/SM4 国密全家桶，defaultKey 硬编码） |
| `xq_crypto.py` | ✅ 国密组件库：SM4-CBC(iv=key)/SM3/SM2 ECDH（自测通过） |
| `xq_negotiate.py` | ✅ ECDH 协商：public_key 接口 → secret/device_id → xq_device.json（48h） |
| `xq_login.py` | ✅ **合龙总装**：三件套+表单 → encryptData → POST login（-phone/-password 传参，2026-12-18 收官） |
| `xq_verify_login.py` | ✅ 登录态 A/B 验证器：access_token 种 cookie → 需登录接口对照 |
| `../tools/build_string_table.js` | 离线字符串表生成器 |
| `../tools/deobfuscate.js` | 全文反混淆翻译器（别名传播 + \u 解码） |
