# 雪球极验登录：真实浏览器状态 + 纯协议验证记录（2026-12-29）

> 关联文档：
> - `xueqiu_geetest_reverse_progress.md`（全流程逆向进度）
> - `xueqiu_geetest_login_flow.md`（抓包链路）
>
> **敏感信息说明**：本文不记录真实手机号、密码、Cookie 值、uid、token、极验 validate。`xq_browser_state.json`、`xq_browser_captured_login.json`、`.xq_browser_profile*`、`xq_device.json` 均含会话数据，不要提交到仓库。

## 1. 背景

- 2026-12-18 纯协议链路（极验 w-A/B/C + SM2 ECDH/SM3/SM4 encryptData）已跑通并完成真账号验收。
- 2026-12-29 复习时重新运行纯协议，出现：

```json
{
  "error_code": 20091,
  "error_description": "系统检测到您的账号存在异常,为了您的账号安全,请验证手机号或邮箱",
  "redirect_url": "/security/validate?..."
}
```

- 同期有头 Playwright 浏览器自动填表 + 脚本滑块（`xq_browser_login.py`，轨迹使用 `bezier_track.gen_track_bezier_human`）可以正常登录，`xq_is_login=1`。
- 20091 是业务层风控二次验证，不是加密链路失败（20082 才是用户名/密码错误）；20091 响应里的 `xq_id_token` 仍是 `uid=-1`，`xq_is_login`/`remember` 会被清空，不能当登录态。

## 2. 统一会话重构与字段语义修正

新增 `xq_session.py`，统一 `xq_negotiate.py` / `wc_try.py` / `xq_login.py` / `xq_verify_login.py` / `geetest_protocol_try.py` / `xueqiu_gee_test_get.py` 的 Session 与设备状态：

- 不再硬编码旧 `XQ_COOKIE`，首次访问雪球首页由服务器 `Set-Cookie` 下发会话 cookie；
- 持久化 `xq_device.json`：`device_id`（ECDH client_id）、`secret`、`fp_device_id`（指纹 cookie `device_id`）、`cookies`、`negotiated_at`；
- `secret` 48h 过期自动重新协商。

按线上 `home.js` / `main.js` 对齐的字段语义：

| 字段 | 来源 | 登录明文用途 |
|---|---|---|
| cookie `device_id` | 浏览器 fingerprintjs 的 32 hex 指纹（x64hash128） | `sid` |
| `DEVICE_INFO.device_id` | `/snb/provider/public_key` 协商返回的 client_id（`web...`） | `ee2eDid` |
| `DEVICE_INFO.secret` | SM2 ECDH 共享密钥经 SM3 截断 32 hex | `secret`，并用于解密登录响应 `data` |

此前 `xq_login.py` 把 `sid` 和 `ee2eDid` 都填成 ECDH client_id，已修正。

统一会话后纯协议仍返回 20091。此时统一会话带的是：

- 服务器下发的 `xq_a_token/xqat/xq_r_token/xq_id_token/cookiesu/u`；
- 协议自己协商的 `device_id/secret`；
- `fp_device_id` 是 `secrets.token_hex(16)` 随机生成的 32 hex；
- **没有**真实浏览器指纹 `device_id`、没有 `smidV2`/`Hm_*`/`HMACCOUNT` 等 JS/统计 cookie，也没有浏览器 profile 的 `DEVICE_INFO` 身份历史。

## 3. 关键实验一：真实浏览器状态 + 浏览器真实 validate → 协议单次登录成功

### 3.1 做法

脚本：`xq_browser_protocol_once.py`

1. 复制 `.xq_browser_profile` 为 `.xq_browser_profile_run`（不修改原 profile）；
2. 清掉登录态 cookie，重新访问 `https://www.xueqiu.com/`，保留真实浏览器生成的：
   - 真实 `device_id` 指纹 cookie；
   - `smidV2`、`Hm_lvt_*`、`Hm_lpvt_*`、`HMACCOUNT`、`.thumbcache_*` 等；
   - localStorage `DEVICE_INFO`（浏览器自己协商的 `device_id` + `secret`，用 `defaultKey` SM4 解密）；
3. 有头 Chrome 走真实登录 UI + 脚本滑块（`bezier_track.gen_track_bezier_human`）完成极验；
4. Playwright 在浏览器即将发出 `/snb/provider/login` 时用 `page.route` 拦截并 `route.abort()`，**浏览器请求不达服务端**，只落盘真实请求 headers/body 与当时 cookie/DEVICE_INFO；
5. 用同一套浏览器状态 + 捕获到的真实极验 validate，由协议侧重建 `encryptData`（与浏览器密文逐字节一致），通过 `curl_cffi` 只提交一次登录请求。

### 3.2 实测结果

```text
[*] 协议 encryptData 与浏览器一致: True
[*] 协议单次 POST /snb/provider/login ... (body_mode=form)
[*] 登录响应 HTTP 200
[!] error_code=0 desc=
[*] 响应 Set-Cookie 条数: 7
    remember=1
    xq_a_token=...
    xqat=...
    xq_id_token=...
    xq_r_token=...
    xq_is_login=1
    u=...
[*] xq_is_login = 1
```

### 3.3 实测浏览器登录请求细节（与旧协议脚本的差异）

| 项目 | 浏览器实际行为 | 旧协议脚本 |
|---|---|---|
| 请求体格式 | `application/x-www-form-urlencoded`，`encryptData=<hex>` | 默认先发 JSON `{"encryptData": ...}` |
| 明文字段 | `remember_me, xq_geetest, username, password, captcha, geetest_challenge, geetest_validate, geetest_seccode, sid, secret, ee2eDid` | 缺少 `captcha: ""` |
| 加密密钥 | `encryptData` 用 `defaultKey`（`0123456789abcdeffedcba9876543210`）做 SM4 | 同 |
| 响应解密 | 登录响应 `data` 用协商 `secret` 解密 | 同 |
| headers | UA Chrome/159、`sec-ch-ua` v159、`origin`/`referer` 等 | 手工拼 headers，`impersonate=chrome152` |

按浏览器明文字段重建后，协议侧 `sm4_encrypt` 与浏览器 `encryptData` 完全一致。

## 4. 关键实验二：不启动浏览器，纯协议注入真实状态单次尝试

脚本：`xq_protocol_with_browser_state_once.py`

流程：

1. 读取本地 `xq_browser_state.json`（真实浏览器 cookies + `DEVICE_INFO` 解出的 device_id/secret）和 `xq_browser_captured_login.json`（真实浏览器登录请求 headers）；
2. 把真实 cookies 注入 `curl_cffi.Session(impersonate="chrome152")`：
   - 真实指纹 `device_id`、`smidV2`、`Hm_*`、`HMACCOUNT`、`.thumbcache_*`、`xq_*`、`cookiesu/u`；
   - `sid = 真实 cookie device_id`，`ee2eDid = DEVICE_INFO.device_id`，`secret = DEVICE_INFO.secret`；
3. 纯协议 GET 首页一次刷新匿名 `xq` token（保留真实 device_id/JS cookie，不开浏览器）；
4. 用浏览器真实 headers 作为 `/snb/provider/*` API 头；
5. **只跑一轮**协议极验 w-A/B/识图/贝塞尔轨迹/w-C；若 w-C 失败则立即结束，不发登录请求；
6. w-C 通过后，用真实 state + 协议 w-C validate 组 `encryptData`（含 `captcha: ""`），以 `application/x-www-form-urlencoded` **单次** POST `/snb/provider/login`，无 JSON 兜底、无重试。

### 4.1 尝试记录

| 次数 | 识图缺口 | 轨迹 | w-C 结果 | 登录结果 |
|---|---|---|---|---|
| 1 | x=180 | 634 点，passtime=1920ms | `{"success":0,"message":"forbidden"}` | 未提交登录，立即结束 |
| 2 | x=107 | 390 点，passtime=1454ms | `success=1`，`score=2` | HTTP 200，`error_code=0`，`login_success=true`，`xq_is_login=1` |
| 3 | x=152 | 519 点，passtime=1801ms | `success=1`，`score=3` | HTTP 200，`error_code=0`，`login_success=true`，`xq_is_login=1` |

关键输出（第 3 次）：

```text
[2] 极验单次（w-A/B/识图/贝塞尔/w-C）:
    缺口 x=152，轨迹 519 点，passtime=1801
    w-C 响应: {"success":1,"message":"success","validate":"...","score":"3"}
[4] 单次 form POST /snb/provider/login → HTTP 200
[5] error_code=0
    响应解密: {"login_success":true,...}
    xq_is_login=1 uid_cookie=set xq_a_token=set
[5] ★ 登录成功
[*] 结束：极验一轮 + 登录一次，未重试
```

## 5. 结论

1. **协议栈本身不是必被拦**：同一套国密加密逻辑，注入真实浏览器状态后，纯协议（无浏览器）也能单次登录成功；`curl_cffi` + 协议 w-C 合成极验可通过。
2. **请求级特征 + 阶梯风控**：不是“账号全局拉黑”或“协议必死”。账号/IP 风险可能触发更严格策略；浏览器状态、真实指纹/JS cookie、真实极验置信度、请求格式/headers 都会被综合评估。
3. **浏览器登录请求格式是一个此前遗漏的差异**：真实浏览器发的是 form-urlencoded（`encryptData=...`），不是 JSON，且明文含 `captcha: ""`。按浏览器方式对齐后，协议重建密文可逐字节一致。
4. **极验 w-C 存在概率性**：本次同一协议脚本一轮得到 `forbidden`，后续两轮 `success=1`（score=2/3）。`forbidden` 属于行为/风控拒绝（可理解为合成轨迹/时序参数未过风险校验），`fail` 属于答案/缺口距离不对。失败后应停止、冷却，不要连续重试。
5. **贝塞尔轨迹每次随机**：`bezier_track.py` 未设 `random.seed`，`gen_track_bezier_human(u)` 每次的控制点、时长、采样步长、停顿、抖动、起手点外壳、`userresponse` 字符选择都随机；但骨架模型固定（三次贝塞尔 + smoothstep + 微抖 + 停顿，终点精确 x=u）。
6. **真实状态仍需注意有效期**：
   - `DEVICE_INFO` / `secret` 约 48h 过期（`expires_time`）；
   - cookies 有过期时间；
   - 同一 profile 的 `device_id` cookie 与 `DEVICE_INFO.device_id` 必须配对；
   - 真实状态仍可能因风控分数/极验置信度失败，保持低频单次。

## 6. 真实参数收集清单

| 类别 | 收集项 | 用途 |
|---|---|---|
| Cookie | `device_id`（真实指纹 cookie） | 登录明文 `sid`；必须与 profile 一致 |
| Cookie | `xq_a_token/xqat/xq_r_token/xq_id_token/cookiesu/u` | 会话 token；首页 GET 可刷新匿名态 |
| Cookie | `smidV2`、`Hm_lvt_*`、`Hm_lpvt_*`、`HMACCOUNT`、`.thumbcache_*` | 浏览器 JS/统计 cookie（本次成功时带有） |
| Cookie | `s`、`bid`、`is_overseas`、`_c_WBKFRo` 等 | 旧抓包出现过；若 profile 有则一起带 |
| localStorage | `DEVICE_INFO`（SM4 加密） | 解密得 `device_id`（→ `ee2eDid`）和 `secret` |
| localStorage | `expires_time` | 判断 ECDH 48h 是否过期 |
| Headers | `user-agent`、`sec-ch-ua*`、`origin`、`referer`、`accept`、`accept-language` | 对齐真实浏览器请求头；`--export-only` 会监听首页 XHR（优先 `/snb/provider/*` > `www.xueqiu.com` > 其他子域）自动采集并写入 state.headers |
| 请求格式 | form-urlencoded `encryptData=<hex>`；明文含 `captcha: ""` 及浏览器字段顺序 | 与浏览器一致 |
| 动态参数 | `xq_geetest`、`geetest_challenge/validate/seccode` | 每次登录/极验动态获取，不能复用旧值 |

不需要收集：canvas/webgl/audio 原始指纹值（服务端只看到 `device_id` 哈希）、全部 localStorage、`GeeTestUser/GeeTestAjaxUser`（本次成功时没有）、密码/手机号（登录时输入）。

## 7. 产出文件

| 文件 | 说明 |
|---|---|
| `xq_session.py` | 统一 Session / `xq_device.json` 持久化 / headers / ECDH 协商 |
| `xq_negotiate.py` | 统一会话 ECDH 协商入口 |
| `wc_try.py` | 极验 w-A/B/C 全流程（w-C 已改用 `bezier_track.gen_track_bezier_human`） |
| `xq_login.py` | 统一会话纯协议登录入口（当前仍默认 JSON；已对齐 sid/ee2eDid/secret 语义） |
| `xq_verify_login.py` | 登录态验证（cookie device_id 改为读 state） |
| `xq_browser_login.py` | 有头 Chrome 自动填表 + 脚本滑块登录（贝塞尔轨迹） |
| `xq_browser_protocol_once.py` | 浏览器状态导出 + 拦截 `/snb/provider/login` + 协议单次提交；支持 `--export-only`、`--from-captured` |
| `xq_protocol_with_browser_state_once.py` | **不启动浏览器**，本地注入真实浏览器状态，极验一轮 + 登录一次，失败不重试 |
| `bezier_track.py` | 贝塞尔拟人轨迹（`gen_track_bezier` / `gen_track_bezier_human`） |
| `xq_browser_state.json` | 浏览器真实状态快照：cookies / `DEVICE_INFO` 解密字段 / localStorage / 真实 XHR `headers`（敏感，勿提交） |
| `xq_browser_captured_login.json` | 真实浏览器登录请求 headers/body（敏感，勿提交） |
| `.xq_browser_profile_run/` | profile 副本（敏感，勿提交） |

## 8. 复现命令

```powershell
# 仅导出浏览器状态（不触发登录/极验；需已有 .xq_browser_profile）
# 会同时保存全量 cookies、localStorage(DEVICE_INFO/expires_time) 和真实浏览器 XHR headers 到 xq_browser_state.json
python xq_browser_protocol_once.py --export-only

# 真实浏览器滑块 + 拦截登录请求（不发给服务端）+ 协议单次提交
python xq_browser_protocol_once.py -phone <手机号> -password '<密码>'

# 不启动浏览器：用本地真实浏览器状态跑纯协议单次（极验一轮 + 登录一次，失败不重试）
python xq_protocol_with_browser_state_once.py -phone <手机号> -password '<密码>'

# 复用已捕获的浏览器登录请求/validate，仅协议提交一次
python xq_browser_protocol_once.py --from-captured -password '<密码>'
```

## 9. 后续注意

- 调试期保持低频单次；遇到 `forbidden` / 20091 立即停止并冷却，避免 `xq_login.py` 旧的多轮重试模式。
- 若要做变量消融（确认真实 cookie 中哪些必须、协议 w-C 与真实 validate 各自权重、JSON vs form、header 细节），应一次只改一个变量，并在冷却窗口内进行。
- 工程最稳方案仍是：有头浏览器真实登录拿带 `xq_is_login=1` 的 cookie，再交给 Python 调后续接口；纯协议方案作为学习/验证链路，依赖真实 profile 状态和极验通过率。
