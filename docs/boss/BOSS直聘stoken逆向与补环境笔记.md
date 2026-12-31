# BOSS直聘 __zp_stoken__ 逆向与补环境笔记

> 日期:2026-12-30
> 场景:广州「爬虫」岗位采集(JD/薪资/公司规模/地址)
> 结论速览:采集闭环已落地(裸 CDP + 页面会话循环,212/218);`__zp_stoken__` 生成算法已完全定位;**最终用 iv8(Python 原生 V8 运行时)达成纯 Python 全协议闭环——seed(任一通道)+ iv8 生成 token + requests 重放 = code=0,全程零浏览器**(见第六章终章);**归因结论:seed 通道无关,生成环境(iv8 的 C++ 层)才是决定因素**(见 6.2.1 交叉矩阵);此前纯 Node vm 失败的记录保留在第三章。

---

## 一、风控体系全景(由外到内四层)

| 层 | 凭证 | 有效期 | 失效表现 | 获取方式 |
|----|------|--------|---------|---------|
| 登录层 | `wt2` / `zp_at` / `wbg`(HttpOnly)+ `bst`(Secure) | ~10 天 | 跳登录 | 登录一次,持久 profile 保存 |
| 风控 token 层 | **`__zp_stoken__`** | **~3 分钟 / ~5 次请求** | `code=37 您的环境存在异常` | 页面 JS 消费 seed 生成 |
| 资源凭证层 | `securityId`(每条职位) | ~10 分钟~1 小时 | `code=17 缺少必要参数` | joblist 响应下发 |
| 客户端指纹层 | TLS/HTTP2 全栈指纹 | - | 文档导航返回 9KB 检查壳、不下发 seed | 真实浏览器 |

**分层设计精髓**:业务接口(wapi)只看 token(宽松),而**发 token 的入口(文档导航)校验全栈客户端指纹(最严)**——「发凭据的门口」比「用凭据的窗口」守得紧。

---

## 二、逆向过程(推导链)

### 2.1 登录态与接口定位

- 登录后 11 个 cookie 全景(含 HttpOnly)从 CDP 层导出;`wt2`/`zp_at` 与 `bst` expires 一致(同一登录响应下发)→ 判定为登录凭证组
- 列表接口:`POST /wapi/zpgeek/search/joblist.json`(form:`page/pageSize/city/query/scene=1`),单条职位自带薪资/公司规模/区域/福利,共 220 条(15 页)
- 详情接口:`GET /wapi/zpgeek/job/detail.json?securityId=<长串>&lid=<lid>.search.<itemId>&_=<ts>`,返回 `postDescription`(JD 全文)/`address`(完整地址)/经纬度/`brandComInfo`
- 请求必需头:`token`(SSR 渲染的 `window._PAGE.token.split('|')[0]`,16 字符)+ `zp_token`(=cookie `bst` 值)+ `traceId`;**缺这三个头会更快触发 37**

### 2.2 stoken 窗口机制的发现(实验矩阵)

| 实验 | 结果 | 推论 |
|------|------|------|
| node fetch 带 cookie 调 joblist(新 stoken) | 前 ~5 次成功 | 纯协议单次可行 |
| 同 stoken 继续请求 | 第 5~6 次 37 | **stoken 有次数/时间窗口(~3 分钟/5 次)** |
| 重新加载页面后继续 | 立即恢复 | **页面加载 = 换新 stoken 的唯一稳定通路** |
| 页内 fetch(无 token 头) | 快速 37 | 头缺失加速暴露 |
| 页内 fetch(完整头) | 连续 4~5 次成功 | 头是「合法客户端」标志 |

### 2.3 生成算法定位(源码证据)

页面 app 包 `app~2.098b5545.js` 模块 49657(已存 `boss/src_app2.js`):

```js
// 常量:u="__zp_stoken__", p="__zp_sseed__", l="__zp_sname__", d="__zp_sts__"
// h(): 创建隐藏 iframe(name="zhipinFrame", src=about:blank)
//   读 cookie 的 seed/sname/sts 三件套
//   iframe 内插 <script src="/web/passport/zp/security-js/<sname>.js">
//   e = n.contentWindow.ABC
//   r(t, n):
//     o = new e().z(t, parseInt(n) + (480 + new Date().getTimezoneOffset()) * 6e4)
//     a.A.set(u, o, 3840, f, "/")        // 写 cookie,有效期 3840 分钟(=2.7天,与实测吻合)
//     clearcookie(p/l/d)                  // 清 seed 三件套
// document.addEventListener("DOMContentLoaded", () => h())
```

要点:
- **生成器 JS 是服务端动态下发的**(`/web/passport/zp/security-js/<sname>.js`,321KB 混淆),按 sname 版本化,可热更新 → **反混淆成果会过期,天然适合补环境路线**
- 输入只有两个:seed 字符串 + 时区修正后的时间戳
- 每次接口响应都会 `Set-Cookie` 新 seed 三件套,但只有**页面导航(SSR)响应种的 seed** 生成的 token 有效(见 4.3)

### 2.4 采集方案演进(三版)

| 版本 | 结果 | 原因 |
|------|------|------|
| 纯协议(node fetch + 固定 cookie) | ❌ 5 次后 37 | stoken 窗口 |
| Playwright(launchPersistentContext) | ❌ 页面加载后被踢到 `about:blank` | **Playwright 常驻启用 CDP Runtime/Page/Network Domain 监听,被 BOSS 反调试检测**(`navigator.webdriver=false`、UA 正常,导航轨迹 `jobs → about:blank` 实证) |
| **裸 CDP(page-level WS + 按需 `Runtime.evaluate`)** | ✅ 稳定 | 与 js-reverse MCP 等价模式,无常驻 Domain,检测不到 |

采集工作循环(`boss/auto_crawl.js`):

```
循环 { 开新标签(加载搜索页,JS 自动轮换 stoken)→ 等 URL 稳定在 /web/geek/jobs
       → 页内 fetch 8 条(间隔 4-6 秒,完整头)→ 关标签 → 冷却 }
37 = 换会话重试;17 = 跳过(下线/过期)
```

其他 CDP 踩坑记录:
- browser-level WS 发 `Target.attachToTarget` + sessionId 路由的 `Runtime.evaluate` 报 `wasn't found`(命令落在 browser session);**必须用 `/json/list` 里每个 tab 自己的 `webSocketDebuggerUrl`(page-level WS)直连**
- `Page.addScriptToEvaluateOnNewDocument` 在 page-level WS 注册成功但**不生效**(marker 未注入)
- BOSS 搜索页是「文档 A 加载 → JS 安全检查 → `location.replace` 到 `_security_check` 文档 B」两段式,`domcontentloaded` 后立刻 evaluate 会报 `SecurityError` 或 context destroyed,要等 URL 稳定

---

## 三、补环境攻坚(核心记录)

### 3.1 转折点:对照实验推翻我的错误结论

我最初手动复刻 `new ABC().z(seed, ts)` 生成 token 被拒后,给出「服务端按 seed 消费资格/上下文校验区分手工 token」的架构解释。**用户驳回**(原话:"根据我的判断 一定是你生成的 __zp_stoken__ 是错误的……你有做对照实现吗 做过控制变量吗")。

补做严格对照实验后:

| 实验 | 结果 | 结论 |
|------|------|------|
| **确定性测试**:同 `(seed, tsAdj)` 调 z() 两次 | **z1 !== z2** | z() 非确定性,有隐藏时变输入(Math.random/Date.now 类) |
| 同入参 diff:T_mine vs T_env | 第 10 字符分叉,长度 461 vs 465 | 无法用输出比对验证(输出随机) |
| **实验 A**:SSR seed(抢截)+ 页面 iframe z() → 替换 cookie → 请求 | **code=0 通过!** | **生成算法一直正确;之前全部 37 的病因 = seed 来源错误(XHR 种的 seed 无效,必须 SSR seed)** |

**方法论教训(重要)**:失败归因有两种病因——(a) 生成物算错/输入错,(b) 生成物对但被上下文拒。**不做同入参对照就无法区分**,在此之上堆自洽的架构推测 = 乱说。token 输出随机 ⇒ 服务端只能「解密验证内容」,不预存期望值 ⇒ 差异必然在输入侧。

### 3.2 SSR seed 的获取(browser-check 门)

- `document_start` 时 SSR 的 `Set-Cookie` 已进 cookie jar,h() 在 DOMContentLoaded 才消费 → **导航后 60ms 高频轮询 `document.cookie` 可抢在消费前截获 seed 三件套**(窗口约 100~900ms,实测第 9~12 次轮询命中)
- 纯协议拿 seed 失败:node fetch / curl_cffi(chrome/chrome131/chrome124/safari184 全试)请求搜索页,**永远收到同一个 9184 字节的壳页、Set-Cookie 为 0**;带浏览器最新 cookie 也一样 → **判定:检查门由客户端全栈指纹(TLS/HTTP2)触发,与 cookie 无关**
- 页面里的 `browser-check-v2.js`(1241 字节)只是 IE/旧浏览器兼容检查,与风控无关
- 结论:**纯 Node 拿不到 SSR seed,seed 必须由真实浏览器的一次导航供应**(哪怕混合方案里浏览器只干这一件事)

### 3.3 security-js 原文获取(无门)

`GET /web/passport/zp/security-js/<sname>.js` 是静态资源,**node fetch 直接 200**(321KB,含 ABC)→ 补环境路线的「版本更换免疫」成立:每次重新下载最新版执行。

### 3.4 z() 的检测栈解剖(hook 记录,存 `env_materials/dom_access_log.json`)

在页面 iframe 里 hook `createElement`(记录型包装),完整还原 z() 的环境采集:

```
canvas.getContext("webgl")   → getExtension(9 个扩展名) + getParameter(37445/37446)
                               = UNMASKED_VENDOR/RENDERER(GPU 型号字符串)
canvas.getContext("2d")      → setAttribute(width,2000)/(height,200)
                               → ctx.textBaseline="top" / font='23px "Arial"' / textBaseline="alphabetic"
                               → fillStyle="#f60" fillRect(125,1,62,20)
                               → fillStyle="#069"   fillText("bzl|abc…Z !\"#$…😃☺", 2, 15)
                               → fillStyle="rgba(102,204,0,0.7)" fillText(同文本, 4, 17)
                               → toDataURL() = 73134 字符 PNG(完整 canvas 指纹,含字体抗锯齿/emoji 渲染)
createElement("iframe")      → contentWindow(未挂载为 null)x2(iframe 环境检测)
```

即 z() = **Canvas2D 指纹 + WebGL GPU 指纹 + iframe 检测 + navigator/screen 指纹 + DOM 行为** 的组合,全部读数加密进 token。服务端解开后逐项与「声称的环境」比对。

hook 环境本身的 token 也被拒(37)→ z 有**反 hook 检测**(如 `createElement.toString()` 是否 `[native code]`)。

### 3.5 vm 逐层补环境(全部尝试记录)

| 轮次 | 补了什么 | 结果 |
|------|---------|------|
| F | 基础 stub(window/document/navigator/location/screen + timers) | ABC 挂载成功,z() 返回 token,37 |
| G | document.cookie 填真实值 | 37(错误码一度变 38=「请登录」,暴露 cookie 组合 bug,已修) |
| H | navigator 真值(plugins/mimeTypes/hc=16/dm=16/screen)+ `window.name='zhipinFrame'` + `window.chrome` | 37(token 前缀随环境值变化,证明环境确实写进 token) |
| J | **canvas 指纹真值回放**(toDataURL 返回 hook 截获的 73134 字符真值、WebGL getParameter 返回真实 GPU 串、ctx 属性接受/方法 no-op、measureText stub) | 37 |
| J+ | **原生伪装层**:全部 stub 函数 `toString() → 'function xxx() { [native code] }'`,对象打 `Symbol.toStringTag`(HTMLDocument/Navigator/Location/Screen/…) | 37 |

**剩余缺口(未排除的深水区)**:
- 属性描述符差异:真实 `document.cookie` 是原型 accessor,vm 是 own data property(`Object.getOwnPropertyDescriptor` 可检测;`delete document.cookie` 真实 false / vm true)
- 原型链与 instanceof:`navigator instanceof Navigator`(vm 无这些类)
- Error stack 格式(vm 的 stack 无浏览器 URL 特征)
- security-js 可能的自检(全局对象完整性校验)

### 3.6 关键中间产物(全部在 `boss/env_materials/`)

- `security_js_9deaa428.js`(321KB 原文,可随时重新下载最新版)
- `dom_access_log.json`(z 的完整 DOM 调用序列)
- `fingerprint.json`(canvas dataURL 全文/GPU 串/屏幕/插件等真值)

---

## 四、当前可用方案(已落地)

**采集**(212/218 已完成,缺 6 条为失效职位):`boss/auto_crawl.js`
- 裸 CDP(端口 9223,同 js-reverse 持久 profile)驱动的会话循环
- 断点续采(按 encryptJobId 去重)、37 自动换会话、17 自动跳过
- 已证伪并留档:Playwright 版 `auto_crawl_playwright.js`(被反调试踢页)

**导出**:`boss/export_excel.py` → `BOSS直聘-广州-爬虫岗位.xlsx`

---

## 五、两条路线(历史决策,当晚即被 iv8 路线终结——见第六章)

### 路线 B:混合方案收工(实验 A 已验证,推荐先做)

**浏览器生成 + 纯协议使用**:

```
[低频] 浏览器(CDP)导航一次 → 抢截 SSR seed → 页内 iframe z() 生成 token(实验 A 全流程)
[高频] node fetch wapi 带该 token → 每个token撑~5次请求/3分钟 → 循环
```

- 浏览器只是「token 供应器」(每 3~5 分钟一次后台导航,无需开新窗口)
- wapi 请求全部纯协议(node fetch 已实测可用)
- security-js 版本更换天然免疫(页面自动执行最新版)
- 改造量小:实验 A 代码(`experiment_a_page_seed.js`)+ `verify.js` 拼装即可

### 路线 A:继续深挖纯 Node 补环境(通用产品级方案,后续课题)

打法是**单变量降级实验**定位 z 的必要检测点:在**真实页面**里故意破坏某一项(如改掉 `createElement` 的 toString / 换掉 document.cookie 描述符)→ 看 token 是否失效 → 反推哪些检测致命 → vm 只补那些,而不是无限逼近整个浏览器。

- 价值:彻底脱浏览器,token 生成全部在 Node,可大规模分布式部署
- 风险:z 的检测栈是多层叠加(canvas+WebGL+反hook+描述符+…),深度未知,业界这类「环境真实性对抗」是无底洞型军备竞赛
- 已确认的技术储备:算法调用形态、SSR seed 抢截、security-js 无门下载、canvas/WebGL 指纹真值采集与回放、原生伪装层工具

**我的建议:先 B 收工(采集需求已满足),A 作为独立逆向课题择期推进。**

---

## 六、终章:iv8 纯 Python 补环境通关(2026-12-30 晚)

> 背景:用户提供吾爱破解帖《iv8:Python 原生 V8 运行时,补环境新思路(附瑞数6/_zp_stoken 等实战)》(tid=2106217)与项目 [HanZzzzz000/iv8](https://github.com/HanZzzzz000/iv8),当晚通关。
>
> **课题本质一句话**:`z()` 生成时把环境特征加密进 token,服务端解包校验「像不像真浏览器」——vm 的 JS stub 露馅所以 37;iv8 的 C++ 层环境本来就做出来了所以过。检测分两层:①生成侧环境特征真实性(主案)②token 内 UA 与请求头 UA 一致性(帮凶)。

### 6.1 为什么 Node vm 补不动、iv8 能补动

Node vm 的补环境是「JS 侧造假的无限逼近」——`Object.getOwnPropertyDescriptor`、原型链/`instanceof`、`Error.stack`、`Function.prototype.toString`、`document.all` 的 `[[IsHTMLDDA]]` 内部 slot……每一层都可用 JS 再补,但层与层之间的边界(枚举顺序、getter this 绑定、native 指纹)永远差口气。
**iv8 是 C++ 层的真实现**:V8 之上用 C++ 直接实现 BOM/DOM(参考 Chromium Blink 的组织方式),`typeof document.all === 'undefined'` 靠 V8 内部 slot 天然成立,`createElement` 天然是 native code——「不是把环境补得像,而是把环境做出来」。

### 6.2 帖子带来的关键认知

| # | 认知 | 说明 |
|---|------|------|
| 1 | **37 响应 body 自带 seed 三件套**(`zpData.seed/name/ts`),纯 Python requests 可得 | 注意:这不是「新通道才有效」——后续交叉实验证明 **seed 通道无关**(见 6.3),body 通道的意义是**免浏览器获取** |
| 2 | iv8 的 location 伪装成 `security-check.html?seed=...&callbackUrl=&srcReferer` 页面 | z() 校验运行上下文,这是「37 后前端跳转补 token」的官方通路;z() 调用也简化为 `z(seed, parseInt(ts))` 原值(不带 h() 的时区修正;实测 ts 原值/时区修正都能过,服务端只验新鲜度) |
| 3 | `canvas.fingerprint.toDataURL.png` 直接配置指纹真值(作者内嵌 66KB PNG) | 实测**连 PNG 都不用配,iv8 默认 canvas 指纹即可过关**——服务端对 canvas 内容本身不做跨档案比对 |

### 6.2.1 seed 通道对照(二次修正归因)

两条通道 seed 数值**不同但同源**(44 字符 base64,公共前缀 21 字符跨客户端稳定 → 服务端同一套发放逻辑):

```
requests 37 body: au6/hDjFXstgiYL1HT8Px | Ms0RLojfCwASbIEhWN+7GE=
浏览器 SSR cookie: au6/hDjFXstgiYL1HT8Px | ODJH2/lCe+rrjlGag/qCtQ=
                   └── 公共前缀(服务端会话标识) ──┘└── 每次发放的随机部分
```

交叉实验矩阵(`experiment_seed_ssr_vs_body.js` / `iv8_stoken_cross.py`):

| # | seed 来源 | 生成环境 | 结果 |
|---|----------|---------|------|
| 1 | SSR cookie seed | 页面 iframe(真实) | 0(实验 A) |
| 2 | XHR cookie seed | Node vm | 37(旧实验 B/D) |
| 3 | SSR cookie seed | Node vm | 37(旧实验) |
| 4 | 37 body seed | iv8 | 0 |
| 5 | **SSR cookie seed** | **iv8** | **0** |

**最终归因:seed 通道无关(SSR cookie / body 皆可,推断 XHR cookie seed 亦然),生成环境才是决定因素**——Node vm 的 JS stub 过不了 z() 的环境真实性检测,iv8 的 C++ 层能过。此前「必须 SSR seed」与「body seed 是特殊新通道」两种说法均不准确。

### 6.3 通关实验矩阵(单变量对照)

| 实验 | 组合 | 结果 | 结论 |
|------|------|------|------|
| E0 | 游客 + iv8 token(Chrome124 环境)+ 124 头 | **38「请登录后使用」** | token 过关,游客闸门拒(发帖时游客可见,现已收紧) |
| E1a | 登录 cookie + iv8 token(124 环境)+ **真实 Chrome159 头** | 37 | **UA 不一致被拒** |
| E1b | 登录 cookie + iv8 token(124 环境)+ **124 头** | **0,15 个职位** | **闭环达成** |

**最终根因链:token 内嵌 UA(iv8 environment)必须与重放请求头 UA 一致**;bst 等设备档案 cookie 不参与此拦截(带 bst 亦过)。

### 6.4 最终方案形态(全程零浏览器)

```
requests.Session()
  ① POST joblist(无 stoken)→ 37 + zpData{seed,name,ts}     ← seed 通道,纯协议
  ② GET /web/common/security-js/{name}.js → 321KB            ← 静态资源,无门
  ③ iv8.JSContext(location=security-check.html?seed=...,
                   config={timezone:"Asia/Shanghai"})
     page.load(<script src=js>) → (new ABC).z(seed, ts)      ← C++ 层环境
  ④ cookies.set("__zp_stoken__", token) 重放(登录 cookie + 一致的 UA + token/zp_token 头)
     → code=0,职位列表
```

- 脚本:`boss/iv8_stoken.py`(加 `--ua124` 参数即走已验证路径;`--no-bst` 可对照)
- 作者原版参考:`boss/iv8_zp_stoken_example.py`(GitHub examples/zp_stoken.py)
- 依赖:iv8 0.1.4(⚠️ pip 官方源才有,清华镜像未同步;本机走 `--proxy http://127.0.0.1:7897` 安装成功)
- 复现验证:两轮独立运行均 code=0

### 6.5 遗留注意

- **UA 一致性是硬约束**:采集长跑若想用真实 Chrome 159 UA,需同步把 iv8 `environment.navigator.userAgent` 覆盖成 159 并回归验证(当前验证的是 124↔124)
- token 窗口依旧是 ~3 分钟/~5 次请求,批量采集按窗口轮换(每次 37 响应都回新 seed,循环取用即可)
- 真实账号限频纪律不变(参考雪球 20091 教训):单轮验证 OK,不要连续轰炸
- security-js 版本更换天然免疫(每次 37 响应给最新 name,随取随执行)

### 6.6 工程化交付:`crawler_iv8.py`(纯协议自驱动采集器)

一条命令跑完的完整采集循环(无需浏览器/CDP/agent 驱动):

```
python crawler_iv8.py                        # 全量:7 关键词列表 + 漏网详情
python crawler_iv8.py --list-only --max-pages 2
python crawler_iv8.py --detail-only          # 只补详情
python crawler_iv8.py --queries 爬虫,逆向工程师 --max-pages 3
```

架构:

| 组件 | 职责 |
|------|------|
| `TokenSupplier` | 37 body 的 seed → iv8 生成 token(security-js 按 name 缓存,版本更换自动重下;实测单次生成 **0.12s**) |
| `ZpClient` | requests + 登录 cookie + `token/zp_token/traceid` 头;**37 自愈**:业务请求 37 → 用响应自带的新 seed 重新生成 token → 原样重试(最多 2 轮) |
| 编排 | 多关键词分页列表(`hasMore` 停)+ 详情(securityId 失效 17 跳过)+ 全局断点去重(jobs_all.json / detail_auto_results.json / det_* 分批 / detail_failed.json 全并入) |

风控纪律(代码内置,2026-12-30 二次强化「37 与账号隔离」):

- **seed 探测走独立游客 session**(无登录 cookie):探测必然的 37 挂在游客/IP 维度,登录账号的业务请求**永不裸奔**
- **token 主动轮换**:用满 3 次或超 120 秒就换(窗口约 5 次/3 分钟,留余量不等 37)
- **业务 37 = 异常事件**:就地换 token + 冷却 600s + 连续 3 次即停机(视为账号/环境被标记)
- 节奏人速:列表 12~25s/页、详情 8~18s/条、关键词 60~120s;单次运行请求上限 250
- 停机保护:38(cookie 失效)/ 37 连续触发 / 非协议响应
- ⚠️ 37 频率与封号的因果未实证(不做真号实验),以上按保守假设设计:降低账号维度的 37 记录 + 降低请求密度

产出:`iv8_crawl_jobs.json` / `iv8_crawl_details.json`(与现有数据同构,`export_excel.py` 可合并导出)。

---

## 七、文件索引(`boss/` 目录)

| 文件 | 说明 |
|------|------|
| `auto_crawl.js` | 采集主脚本(裸 CDP,断点续采) |
| `auto_crawl_playwright.js` | Playwright 版(留档,被反调试踢页) |
| `export_excel.py` | 数据合并导出 xlsx |
| `experiment_a_page_seed.js` | **SSR seed + 页内生成验证(补环境路线的核心通过实验)** |
| `experiment_b~e2*` | seed 获取路线探索(node fetch / curl_cffi) |
| `experiment_f_vm.js` / `experiment_g_instrument.js` / `experiment_h_real_values.js` / `experiment_j_replay.js` | vm 补环境逐层迭代(stub→打桩→真值→指纹回放→原生伪装) |
| `experiment_i_dom_hook.js` | 页面 hook 解剖 z 的 DOM 检测清单 |
| `experiment_z_v3.js` | 确定性测试 + 真实输入输出抢截(推翻旧结论的实验) |
| `iv8_stoken.py` | **终章:iv8 纯 Python stoken 生成(已验证 code=0,加 `--ua124`)** |
| `crawler_iv8.py` | **工程化:纯协议自驱动采集器(iv8 供 token + 37 自愈 + 断点续采 + 限频)** |
| `iv8_stoken_cross.py` | 交叉实验:SSR seed + iv8(seed 通道无关性证明) |
| `experiment_seed_compare.py` / `experiment_seed_ssr_vs_body.js` | seed 通道对照(body vs Set-Cookie vs SSR 数值对比) |
| `iv8_zp_stoken_example.py` | iv8 官方 examples/zp_stoken.py 原版参考 |
| `iv8_article.txt` / `extract_article.py` | 吾爱破解 iv8 帖子正文提取 |
| `env_materials/` | security-js 原文 / DOM 访问清单 / 指纹真值 |
| `src_app2.js` | 页面 app 包(模块 49657 = stoken 生成调用方) |
| `session.json` / `debug_*.json` | 凭证与接口样本(含敏感 cookie,勿外传) |
| `jobs_all.json` / `detail_auto_results.json` | 采集数据(218 职位列表 + 212 详情) |

---

## 附:错误码速查

| code | 含义 | 处置 |
|------|------|------|
| 0 | 成功 | - |
| 17 | 缺少必要参数(securityId 失效/职位下线) | 重新刷列表拿新 securityId,或跳过 |
| 36 | 频控/操作频繁(2026-12-30 实测:连续 ~33 个搜索请求后触发;挂在登录账号维度,游客探测不受影响;冷却期单发也 36) | 停止列表请求,冷却 30~60 分钟;`probe_once.py` 验证 36 消失再续采 |
| 37 | 您的环境存在异常(stoken 无效/窗口耗尽) | 换新 stoken(页面导航) |
| 38 | 环境异常,请登录后使用(cookie 缺 HttpOnly 登录凭证) | 合并完整 cookie |
