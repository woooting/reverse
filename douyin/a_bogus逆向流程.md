# 抖音 Web 端 `a_bogus` 逆向流程记录

本文记录对抖音评论接口 `/aweme/v1/web/comment/list/` 中 `a_bogus` 参数的定位、生成方案与本地验证过程。目标是**不依赖浏览器，在本地生成有效的 `a_bogus` 并请求到真实评论数据**。

## 结论摘要

- 评论接口 query 中真正的动态签名参数是 `a_bogus`；`msToken` 是动态令牌，`verifyFp` / `fp` 是验证码 SDK 补的指纹参数。
- `a_bogus` 由 `bdms_1.0.1.19_fix.js` 中的 `window.fetch` 包装器注入，该包装器的核心逻辑由内嵌的 JSVMP 保护。
- `webmssdk.es5.js` 的 `byted_acrawler.frontierSign` 只产出 `X-Bogus`，`runtime_bundler_34.js` 的 `webSignUrl` 产出的是 `x-secsdk-web-signature`，两者都不是评论接口的 `a_bogus`。
- 当前采用「补环境执行原签名脚本」方案：在 Node + jsdom 中加载 `bdms`，调用 `bdms.init({ paths: ['/aweme/v1/web/'], boe: false })`，拦截其包装后的 `fetch` 拿到本地生成的带 `a_bogus` 的 URL。
- 配合导出的登录态 Cookie、浏览器 UA 和 `curl_cffi` 的 Chrome 指纹，已实测返回 `HTTP 200`、`status_code: 0` 和真实评论数据。

## 涉及文件

所有产出与下载的脚本均位于 `douyin/` 目录：

| 文件 | 用途 |
| --- | --- |
| `bdms_1.0.1.19_fix.js` | 从抖音下载的签名核心脚本（含 JSVMP 解释器与字节码） |
| `sign_a_bogus.js` | 本地签名器：输入不含 `a_bogus` 的 URL，输出带 `a_bogus` 的 URL |
| `douyin_comment_client.py` | 端到端评论客户端：本地生成签名并发送请求，打印真实数据 |
| `douyin_login_state.json` | 导出的登录态（含明文 Cookie，敏感文件，禁止提交或外传） |
| `last_comment_response.json` | 最近一次评论接口的原始响应 JSON |
| `package.json` / `node_modules/` | 本地离线安装的 jsdom 依赖 |
| `client-entry_*.js`、`app_chunk_*.js`、`chunk_22709.js` | 分析调用链时保存的业务代码片段 |
| `captcha_index.js`、`sdk-glue.js`、`webmssdk.es5.js`、`frame0_script3201.js` | 分析安全 SDK 链路时保存的脚本 |

## 接口与参数分析

评论接口示例：

```text
https://www.douyin.com/aweme/v1/web/comment/list/?aweme_id=7626226229896678656&cursor=0&count=5&...
```

query 参数分类：

| 参数 | 类型 | 说明 |
| --- | --- | --- |
| `a_bogus` | 核心签名参数 | 与完整 URL、环境信息等绑定，篡改任意业务参数都会导致签名失效 |
| `msToken` | 动态令牌 | 约 107 字符的 anti-crawl token，参与签名 |
| `verifyFp` / `fp` | 设备指纹 | 验证码 SDK 注入，两个值通常相同 |
| `webid` | 设备标识 | 环境参数，参与 URL 拼串 |
| `uifid` | 设备指纹 ID | 来自 `UIFID` Cookie |
| `whale_cut_token`、`rcFT` | 业务参数 | 可为空 |
| 其余 `browser_*`、`screen_*`、`version_*` 等 | 客户端环境参数 | 明文上报，参与签名拼串 |

## 逆向流程

### 1. 静态搜索失败，排除干扰项

在页面加载的脚本中搜索 `a_bogus` 没有任何明文匹配，说明签名逻辑被混淆或放进了 VM 字节码中。

随后验证两个疑似入口：

- `webmssdk.es5.js` 中的 `window.byted_acrawler.frontierSign({ url })` 只返回 `{"X-Bogus": "..."}`；
- `runtime_bundler_34.js` 中的 `webSignUrl(url)` 只追加 `timestamp` 和 `x-secsdk-web-signature`，且其 `webSign` 策略保护路径列表不包含评论接口。

两者均不是评论接口实际使用的签名器。

### 2. 用 XHR 断点查看评论请求调用栈

使用 WDH MCP 在 `/aweme/v1/web/comment/list/` 上设置 XHR 断点并刷新页面，命中后查看调用栈，看到多层请求包装：

```text
runtime_bundler_34.js       策略引擎 / 请求改写
sdk-glue.js                 window.fetch 包装
bdms_1.0.1.19_fix.js        VM 包装函数
captcha/index.js            注入 verifyFp / fp
uc-secure-dtrait-core       请求诊断 / bd-ticket-guard 处理
业务代码
```

同时在源码中搜索业务参数 `whale_cut_token`、`pc_img_format`，定位到评论请求构造位置在 `client-entry~3.6d540aca.js`，通过 `U2()` 进入 axios 实例。但 axios 层并没有 `a_bogus` 生成逻辑，说明签名发生在更底层的全局请求拦截层。

### 3. 关键实验：任意 fetch 也会自动带签名

在页面中直接执行一个最简 `fetch`，仅带少量业务参数：

```js
fetch('/aweme/v1/web/comment/list/?device_platform=webapp&aid=6383&aweme_id=...&cursor=0&count=1&item_type=0')
```

实际抓包得到的 URL 被自动补全为：

```text
...&verifyFp=...&fp=...&msToken=...&a_bogus=...
```

这说明 `a_bogus` 由全局 `window.fetch` 包装器自动注入，而不是业务代码自己拼接。

### 4. 逐层确认签名发生的准确位置

在 `runtime_bundler_34.js` 的 `onRequest` 处设置代码断点，触发请求暂停后，在不同调用栈帧中读取 URL：

| 栈帧层 | URL 状态 |
| --- | --- |
| 外层业务包装（`47071.a59c1cde.js`） | 原始干净 URL，无验证码参数、无 `a_bogus` |
| `captcha/index.js` 的 `window.fetch` 包装器 | 已追加 `verifyFp` 和 `fp` |
| `bdms` VM 包装之后、进入 `sdk-glue` 时 | 已追加 `msToken` 和 `a_bogus` |

由此确认签名链路为：

```text
原始 URL
  -> 验证码 SDK 补 verifyFp / fp
  -> bdms 包装器补 msToken / a_bogus
  -> sdk-glue -> runtime_bundler -> 真正的 fetch
```

核心签名器是 `bdms_1.0.1.19_fix.js`。

### 5. 分析 bdms 的 JSVMP 结构

`bdms_1.0.1.19_fix.js` 大小约 147 KB（gzip 约 67 KB，压缩为 2 行），结构包括：

- 普通 JS 部分：polyfill、监控上报、`bdms.init` / `getReferer` 等暴露接口、`window.fetch` 入口包装器；
- VMP 部分：自定义字节码、字符串表、被包装的入口函数，以及 `X / d / y` 等解释器函数和 `J(...)` 注册逻辑；
- 解释器按自定义 opcode 分发执行，变量放在 VM 栈/调用帧中，源码里搜不到 `a_bogus` 明文；
- 外层入口函数通常形如 `function(){ return X(e, this, arguments, r) }`，调用进入 VM 解释器。

因此它属于典型的 **JSVMP（JS 层自定义虚拟机保护）**：解释器本身仍是 JS，由 V8 解释或 JIT 执行；被保护的核心签名逻辑已经编译为自定义字节码，而不是普通 JS 函数。

### 6. 在 jsdom 中补环境执行签名脚本

思路是不反虚拟化，直接把 `bdms` 放进本地 JS 环境跑起来：

1. 在 Node 中创建 jsdom 窗口，设置页面 URL、referrer；
2. 提供 `crypto.getRandomValues`、`Headers`、`Request`、`Response` 等浏览器对象；
3. **先放一个假的 `window.fetch`**，它只记录最终传给它的 `input` URL 并返回假响应；
4. 加载 `bdms_1.0.1.19_fix.js`；
5. 调用 `window.bdms.init({ paths: ['/aweme/v1/web/'], boe: false })` 开启目标路径的签名逻辑；
6. 调用 `window.fetch(baseUrl)`，假 fetch 收到的 URL 即已被 `bdms` 追加了 `a_bogus`。

关键点：

- `paths` 必须包含目标接口路径，例如 `['/aweme/v1/web/']`；不匹配路径时 `bdms` 不会改写 URL；
- 假 `fetch` 必须在加载 `bdms` 之前赋值，因为 `bdms` 加载时就会用 VM 包装应用现有的 `window.fetch`；
- jsdom 会提示 canvas `getContext()` / `toDataURL()` 未实现，但签名逻辑不依赖这些 API，不影响结果。

### 7. 使用导出登录态发真实请求

本地生成 URL 后，从 `douyin_login_state.json` 读取：

- `cookie_header`：完整 Cookie 请求头（含 HttpOnly 会话票据）
- `user_agent`：浏览器 UA

使用 `curl_cffi.requests.get(..., impersonate="chrome")` 发送请求，避免 Python 默认 TLS 指纹差异。

实测结果：

- `cursor=0, count=5`：`HTTP 200`、`status_code: 0`、返回 5 条评论、`has_more: 1`
- `cursor=5, count=2`：`HTTP 200`、`status_code: 0`、返回 2 条评论、`has_more: 1`

两次生成的 `a_bogus` 不同，均能正常返回数据。

## 脚本使用

### 只生成本地签名

```bash
node douyin/sign_a_bogus.js "<不带 a_bogus 的完整 URL>"
```

输出带 `a_bogus` 的完整 URL。

### 查看真实评论请求与响应

```bash
python douyin/douyin_comment_client.py --aweme-id 7626226229896678656 --cursor 0 --count 5 --show-comments 5 --print-url
```

运行后会输出：

- 实际发出的完整签名 URL（含 `a_bogus`）
- HTTP 状态码与接口 `status_code`
- 评论条数、`has_more`、下一页 `cursor`
- 前 N 条评论的昵称、uid、点赞数和正文
- 原始响应保存路径 `douyin/last_comment_response.json`

## `a_bogus` 特征

- **不是固定值**：同一 URL 连续生成两次，得到的 `a_bogus` 也不同；带不同值请求均可成功，说明其包含时间/随机等动态因子，不要缓存复用同一个签名。
- **与 URL 参数绑定**：修改 `aweme_id`、`cursor`、`count` 等参数后需要重新生成。
- **受环境影响**：UA、`webid`、`uifid` 等环境参数参与签名，当前脚本中的环境参数与导出的登录态保持一致。

## 踩坑记录

- 在页面上设置 XHR 断点后页面会处于 paused 状态，此时调用依赖主线程执行的 `browser_state` 等工具可能超时；处理方式是移除断点并 `resume`，页面卡死时重新加载页面。
- 在页面中直接调用 `window.use("webSignUrl")` 可能触发阻塞，导致主线程卡住；排查签名链路时优先用断点暂停读取变量，而不是随意调用可疑全局函数。
- 不要把 `bdms` 的签名与前三个干扰项混淆：`frontierSign` 产出 `X-Bogus`，`webSignUrl` 产出 `x-secsdk-web-signature`，只有 `bdms` 的 fetch 包装器产出评论接口需要的 `a_bogus`。
- `douyin_login_state.json` 包含完整登录 Cookie，等同于账号控制权；不要提交到 Git，也不要发送给其他人。

## 局限与后续方向

- 当前方案是**补环境执行 VMP**，不是纯算法还原；本地运行依赖 jsdom 和 `bdms_1.0.1.19_fix.js` 这份脚本。
- 如果抖音更新 `bdms` 版本或调整 VM 逻辑，需要替换对应的 `bdms_*.js` 并重新验证签名结果。
- 如果后续要脱离 jsdom 或还原纯算法，需要进一步分析 `bdms` 的 VM 解释器（opcode 映射、字节码解码、handler 语义），或采用动态 trace + 数据流分析定位真正影响 `a_bogus` 的关键指令链。
