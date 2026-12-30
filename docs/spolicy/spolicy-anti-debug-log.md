# spolicy.com 反调试调查记录

- 记录日期：2026-12-12（调查起始 2026-12-08）
- 本文档只记录已观测到的现象、测试操作与结果，不含推断与猜测；所有"原因未查明"均表示未经验证。

## 1. 目标与环境

| 项 | 内容 |
|---|---|
| 站点 | www.spolicy.com |
| 测试页面 | `/typePolicy?id=6&name=公示公告` |
| 前端形态 | Vite 打包 SPA，主入口 `/assets/index-42e51312.js`（`type="module"`，hash 文件名，历次刷新未变化） |
| 页面其余脚本 | 百度统计 `hm.baidu.com/hm.js?6146f11e...`（async）；聊天机器人内联脚本（defer，按 cId/域名条件加载 `aq.pogpt.cn/embedChatbot.js`） |
| HTML 中 vmp js 引用 | 无。完整核对过页面 HTML，脚本仅上述三处 |
| 调试环境 | Chrome DevTools（Windows），Local Overrides（本地映射目录 `test/`，映射 `www.spolicy.com/assets/index-42e51312.js`） |

## 2. 反调试手段（观测到的现象）

### 2.1 动态生成的无限 debugger

- 所有静态 js 文件源码中均未发现 `debugger` 语句；DevTools 暂停时显示其来自动态生成的 VM 脚本（VM53），内容原文：

  ```js
  (function anonymous(
  ) {
  debugger
  })
  ```

- 最初观测（对话开始时的报告）：该 debugger 位于一个**独立的 vmp js 文件**中；在 DevTools 打开状态下刷新页面，每次都会出现一个**文件名随机的新 vmp js 文件**，内容相同。
- 后续观测（DevTools 调用栈）：暂停时调用链位于主文件内：

  ```
  (anonymous)   VM53:3
  c             index-42e51312.js:1
  xrTLg         index-42e51312.js:1
  o             index-42e51312.js:1
  ```

- 暂停帧 Scope 观测：Local 作用域含 `this: String` 与 `script` 变量。
- 暂停时页面状态："Paused in debugger"——页面可滚动、无法点击（JS 执行冻结）。

### 2.2 环境自毁（反注入 / 反 hook）

出现过两种表现：

- **表现 A**（最初，hook 注入被检测后）：整页停止渲染；刷新后无任何 network 请求；页面完全不可用；即使不出现 debugger 暂停，页面也不可用。
- **表现 B**（当前持续状态）：DevTools 打开状态下刷新页面 → 立即白屏，页面不可操作，注入的代码不执行；**清空站点数据 + Disable cache 后仍未恢复**（见测试 T11）。

### 2.3 代码混淆特征（Scope 侦察观测）

- 函数名为单字母（`d`、`l`、`p`、`r`、`t`、`a`、`c`、`n` 等），签名统一为 `(e, t, n, r, a)`。
- 作用域内存在键名随机的字符串表对象（Local 作用域对象 `f` 与 Closure 作用域对象 `u`，两处值相互对应），观测到以下字符串值：

  | 字符串值 | 备注 |
  |---|---|
  | `'while (true) {}'` | 作用域中可见的字符串值，用途未验证 |
  | `'counter'` | 同上 |
  | `'constructor'` | 同上 |
  | `'IDBOK'` | 同上 |
  | `'rUNjY'` | 同上 |
  | 形如 `(((.+)++)+$` 的正则样式字符串 | 两次截图识别结果略有出入 |

  （字符串表中另有两个函数值 `ƒ (e,n)`；各字符串的具体用途均未验证。）

## 3. 测试时间线

| # | 操作 | 结果 |
|---|---|---|
| T1 | 用户自行以 hook 方式注入反调试绕过代码（对话开始前的尝试） | **被检测，触发表现 A**：整页不渲染、刷新后无任何 network 请求、页面不可用 |
| T2 | Local Overrides 修改主 js：文件头插入 `console.log("123")` | 页面正常渲染；debugger 照常暂停；**未触发自毁**（文件内容修改不被检测）。附加观察：控制台未见 console.log 输出（原因未查明；T5 证明该行代码实际执行） |
| T3 | 获取页面 HTML 并完整分析 | HTML 仅含 3 处脚本（见第 1 节），无任何 vmp js 引用 |
| T4 | 在插入的 `console.log("123")` 行设断点，**关闭 DevTools** 后刷新 | 无暂停（DevTools 关闭时断点不生效） |
| T5 | 同一断点，**DevTools 打开**刷新 | 断点命中 `index-42e51312.js` 第 1 行，"Paused on breakpoint"；Scope 显示 Module 作用域（大量顶层变量 undefined）→ **插入代码被执行，Overrides 通道有效**（有截图） |
| T6 | 将插入代码替换为 Function 构造器 Proxy hook（拦截 `new Function` / `constructor` 中含 `debugger` 的代码串并替换后再构造；`window.Function` 与 `Function.prototype.constructor` 均指向 Proxy；对动态插入的 iframe 的 contentWindow 同步打补丁；**该版本未拦截 eval**） | 刷新后未触发自毁；但**仍停在 debugger**——VM53 显示 `(function anonymous(){debugger})`，页面处于 Paused in debugger（可滚动、不可点击）。注意：此时 hook 占文件前 27 行，而调用栈 `c`/`xrTLg`/`o` 帧行号仍均为 `index-42e51312.js:1`（有截图） |
| T7 | 在 T6 暂停状态展开 Scope 侦察 | 见 2.3 节 |
| T8 | Console 输入 `window.Function` / `window.eval` | 均显示 `ƒ ... { [native code] }`。注：Proxy 包装的函数在控制台同样渲染为被包装目标样式，**该检查无法区分是否被 hook**，不作为依据（有截图） |
| T9 | hook 首行添加 `window.__hook_ok = true`，刷新后在 Console 读取 | `undefined` → **hook 代码未执行** |
| T10 | 文件回退为 `console.log("123")` 版本，DevTools 打开刷新 | 无 console 输出；**页面直接白屏自毁，无法操作**（表现 B 首次出现）。备注：用户前后两次描述略有差异——先描述为"一直被 vmpjs 断点卡住"，后修正为"直接环境自毁白屏" |
| T11 | 恢复尝试：Application → Storage → **Clear site data**（全选：localStorage / cookies / IndexedDB / Service Workers 等）+ Network 面板勾选 **Disable cache**，再刷新 | **无效**：DevTools 打开刷新仍白屏自毁 |

## 4. 当前状态（截至 2026-12-12）

- DevTools 打开 + 刷新 → 立即白屏自毁，插入代码不执行（console 无输出）。
- 清站点数据 + Disable cache 未能恢复。
- Overrides 通道在 T5 曾确认有效（断点命中插入代码）；T9（`__hook_ok` 为 undefined）与 T10（无 console 输出）表明插入代码不再执行。T5 与 T9/T10 之间的差异原因未查明。

## 5. 未确认 / 未测试事项

- 表现 B 状态下，**DevTools 关闭**时刷新页面是否正常（未测试）。
- **无痕窗口**（干净 profile）访问同一页面的表现（未测试）。
- Service Worker 注册情况（未检查）。
- 新 vmp js 文件的产生机制（HTML 中无引用；其出现与 DevTools 打开状态的关联仅为行为观察）。
- T2 中 console.log 无输出的原因。
- T5（通道有效、页面正常）到 T10（通道无效、白屏自毁）之间站点行为发生变化的原因；期间发生的操作为 T6–T9 的 hook 版本替换与多次刷新。
- T6 时调用栈行号均为 `:1` 与 T9 `__hook_ok === undefined`，同 T5 的通道有效证据之间的矛盾（未查明）。

---

## 6. 2026-12-15 补充：CDP 实验、机制还原与解决

> 本节基于 Playwright + CDP 自动化实验（脚本与数据在 `spolicy/experiments/`），对前文 12-12 的观测做补充。
> 标注：本节内容来自已执行的实验与已还原的运行时源码；未经验证的推断会明确标注。

### 6.1 关键认知（方法论）

- **先看调用栈，再动手**：暂停在 debugger 时，DevTools 的 Call Stack（程序化手段：CDP `Debugger.paused` 事件的 `callFrames`）直接给出反调试函数的文件名、列偏移、函数名、作用域。此前不看调用栈就直接写 hook，是在"打假想敌"——不知道函数在哪、怎么调用、生成路径是什么，只能靠猜。
- **先确认行为，再谈绕过**：用对照实验把触发条件钉死（无调试器 / DevTools UI / 仅 CDP `Debugger.enable` / 跳过暂停），再选择 hook 点。
- **暂停帧上可以直接读作用域和源码**：`Debugger.evaluateOnCallFrame` 可在暂停帧内调用局部解码函数、dump 字符串表、取 `s.toString()` 原文；比静态硬啃 1.28MB 混淆代码快得多。
- **hook 公共入口而不是闭包内部函数**：闭包里的局部函数外部拿不到引用；它必经的公共 API 是所有实例共用、唯一的可 hook 点。
- **hook 要评估副作用**：只替换生成内容但继续调用原生构造器 → 每轮递归仍新建 VM 脚本 → DevTools 打开时 `Debugger.scriptParsed` 事件洪泛 → DevTools 前端被灌死、页面拖卡。

### 6.2 已确认的触发条件（对照实验）

| # | 条件 | 结果 |
|---|---|---|
| E1 | 全新干净 profile、无 DevTools、无注入（普通用户视角） | 页面完全正常：30 个请求全 200，`readyState: complete`，正文 5324 字（补齐前文"DevTools 关闭时是否正常"的未测项）。未观察到 Service Worker 注册事件 |
| E2 | 仅加 `--auto-open-devtools-for-tabs`（DevTools UI 打开） | 进入无限 debugger 暂停 |
| E3 | 不开 DevTools UI，仅 CDP `Debugger.enable` | 同样命中 `Debugger.paused`（reason=other，hitBreakpoints 空）；每次 resume 后立刻再暂停，栈帧 9→11→13→15→17 加深，局部变量 `e` 0→1→2→3→4 |
| E4 | `Debugger.enable` + `Debugger.setSkipAllPauses(true)` | 0 次暂停，页面完整正常加载 |
| E5 | 页面加载完成、空闲 3~5 秒后再 `Debugger.enable` | attach 后约 2 秒内暂停；首次暂停 4 帧，栈底为 `o$5`（无 JS 调用者，定时器回调特征）；resume 后继续递归加深 |
| E6 | 无调试器、无 hook，CPU Profiler 采样 | 调用树出现 `n → ouSDb → o$5 → yzPgf → s → lMnxk → s → …`，`s` 节点 728 个，`s` 被采样命中（说明无调试器时该函数照样在页面加载时执行） |
| E7 | init script 注入 Function Proxy hook + `Debugger.enable` | 0 次暂停，页面正常（`readyState: complete`，正文 5503 字），无自毁 |
| E8 | route 改写响应：只在第一份 `s` 入口插入 `return;` | 仍暂停（转移到 col 810081/810833，第二份 `s` 继续触发）；最终 `Target crashed` |
| E9 | E7 的 hook 版（替换字符串后仍调用原生 `Function`）统计 `scriptParsed` | 65 秒 298,866 个（VM 匿名 298,855 个），约 4~7 千/秒 → DevTools 面板卡死、页面卡顿 |
| E10 | hook 对"纯 debugger 代码"直接返回缓存空函数 NOOP（不调用原生 Function） | 0 次暂停；10 秒内 `scriptParsed` 共 61 个（VM 50 个），第 5 秒起 0/秒；页面正常（完整 5253 字） |

结论：**触发条件是"调试器 attach 后 `debugger` 语句真的暂停"**，与 DevTools 窗口/UI 特征无关；只要不暂停（跳过暂停/no-op），反调试即失效。

### 6.3 反调试机制（已还原）

- **类型**：javascript-obfuscator 的 `debugProtection` + `selfDefending` 模板（定时/递归重复触发）。
- **位置**：线上原始主 JS（1 行压缩，取回版本 1,287,327 字节，`spolicy/experiments/out/index-online.js`）里 `function s(e){` 模板共 **2 处**：字符偏移 **757267** 与 **806796**（其余 5 处同名 `s` 为正常业务代码）。
- **暂停时的完整调用栈**（页面加载第一次暂停）：
  ```
  #0 (anonymous)  VM 脚本： (function anonymous(\n) {\ndebugger\n})   长度 36，每次新 scriptId
  #1 s            col 760709
  #2 yzPgf        col 757209   包装函数 function(e,t){return e(t)}，即 s(0) 的调用者
  #3 o$5          col 761854
  #4 ouSDb        col 736690   function(e){return e()}
  #5 (anonymous)  col 738764
  #6 n            col 735997
  #7 (anonymous)  col 739014
  #8 (anonymous)  col 739017   模块顶层初始化链
  ```
  迟到 attach 时的暂停栈只有 4 帧：`anonymous → s → yzPgf → o$5`（`o$5` 为栈底，说明是定时器回调周期触发）。
- **字符串表**（在暂停帧 dump 得到，`string_table.json`）：`debu` + `gger`、`stateObject`、`action`、`counter`、`while (true) {}`、`function *\\( *\\)`、`\\+\\+ *(?:[a-zA-Z_$][0-9a-zA-Z_$]*)`、`init/chain/input` 等，以及大量包装函数 `function(e,t){return e(t)}`、`e!==t`、`e===t`、`e+t`、`e/t`、`e%t` 等。
- **`s(e)` 结构**（`s_source.js` / `s_readable.js`）：
  - 参数 `e` 是数字计数（`counter`），首次调用 `s(0)`；`typeof e === "string"` 时有模板自带的早退分支。
  - 每轮核心：`(function(){...})["constructor"]("debu"+"gger")["apply"]("stateObject")` ≈ `Function("debugger")`（**普通调用**，不是 `new Function`；`this` 被设为字符串 `"stateObject"`，另一处为 `.call("action")`）。
  - 末尾 `s(++e)` 递归；`e % 20 === 0` 时进入含 `while (true) {}` 与正则的 selfDefending 检测分支。
  - 无调试器时 `debugger` 是空操作，递归/循环瞬间跑完（页面无感）；有调试器时每轮都暂停 → 无限 debugger，页面 JS 冻结。
  - 每次 `Function("debugger")` 生成新匿名脚本（V8 每次新 scriptId）——这就是前文"每次出现新 vmp js 文件/VMxx"的来源：**不是网络文件，是运行时动态脚本**。
- **执行时机**：主入口 module 顶层初始化阶段同步调用一次；之后由 `o$5` 定时器回调周期重入 `s(0)`，页面存活期间持续触发。

### 6.4 解决过程与最终方案

1. **为什么不能直接 hook `s`**：`s` 是闭包内局部函数声明，不在 `window` 上，外部注入拿不到引用。
2. **为什么不能改源码让 `s` 短路**：E8 证明只短路第一份 `s`，第二份（806796）照常进入无限 debugger，且页面最终 crashed（是否触发 selfDefending 未查明）。改动成本高、风险大。
3. **最终切入点：`Function` 构造器**（`s` 必经的公共入口）
   - `(function(){}).constructor` 取自 `Function.prototype.constructor`，调用形式是普通调用 → Proxy 需同时拦 **`apply`** 与 `construct`；
   - 同时替换 `Function.prototype.constructor` 与 `window.Function`；
   - 拦到含 `debugger` 的代码串时拦截（这解释了前文 T6 失败的可能原因：只拦了 `new Function`/construct，没拦普通调用 `apply`；T9 另表明当时 hook 代码未执行）。
4. **副作用及修复**：第一版 hook 把 `debugger` 替换为空串后仍调用原生 `Function`，每轮递归新建 VM 脚本 → E9 的 `scriptParsed` 洪泛（6 秒 29.8 万，4~7 千/秒）把 DevTools 前端拖死。最终版对**纯 `debugger` 代码直接返回缓存的空函数 NOOP**，根本不调用原生 `Function` → E10：`scriptParsed` 61 个后归零，0 暂停，页面正常。
5. **落地实现**：Tampermonkey 脚本 `spolicy/experiments/spolicy-bypass.user.js`（v1.2）
   - `@match https://www.spolicy.com/*`（注意域名拼写：写错成 spolicys 会"启用但没匹配上"）
   - `@run-at document-start`、`@grant none`，先于页面脚本安装 Proxy；带 `<script>` 注入主世界 + MutationObserver 的双保险
   - 前置条件：Chrome 扩展详情页需打开"允许运行用户脚本"开关
   - 效果：DevTools 打开状态下刷新/长时间运行均不再暂停，也不再卡顿

### 6.5 前文第 5 节未确认事项的更新

- **DevTools 关闭时/干净 profile**：正常（E1）。
- **无痕窗口/干净 profile**：用全新 profile 验证正常（E1）。
- **Service Worker**：监听无事件，未观察到注册。
- **新 vmp js 的产生机制**：已查明——动态 `Function("debugger")` 匿名脚本，每次新 scriptId，非网络请求。
- **T2 console.log 无输出**、**T5→T10 通道/白屏矛盾**：仍未查明；本轮干净环境下未复现表现 A/B 自毁（E7/E10 hook 后页面正常）。
- **T6 为何仍暂停**：可能原因见 6.4 第 3 点（未验证原 T6 代码细节）。

### 6.6 产物清单（`spolicy/experiments/`）

- 实验脚本：`visit.py`、`visit_devtools.py`、`visit_devtools2.py`、`visit_nodevtools_dbg.py`、`test_skip.py`、`probe1.py`/`probe2.py`/`probe3.py`、`profile_s.py`、`test_late_debugger.py`、`test_late2.py`、`test_bypass.py`、`count_scripts.py`/`count_scripts2.py`
- 还原数据：`out/index-online.js`（线上原版 JS）、`out/s_source.js`、`out/s_readable.js`、`out/string_table.json`、`out/dec_map.json`、各实验 `out/*.log` 与 `out/profile_s.json`
- 最终绕过脚本：`spolicy-bypass.user.js`（v1.2）
