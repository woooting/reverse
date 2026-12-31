# 雪球登录工程化使用指南

> 工作目录：`D:\workspace\project\逆向\reverse`
> 目标：说明现有脚本的**使用流程、核心文件、输入输出落盘物**，方便直接接入工程。
> 本文只写“怎么用 / 怎么调用 / 落盘什么”，不展开逆向原理。

---

## 1. 推荐链路概览

```text
真实浏览器持久化 profile（已有 .xq_browser_profile）
        │
        │  一次：导出真实浏览器状态（不触发登录/极验）
        ▼
xq_browser_state.json
        │
        │  单次：纯协议极验 + 单次登录（不开浏览器、不重试）
        ▼
xq_login_cookies.json   ← 响应 Set-Cookie / 合并 cookie / Cookie 串
        │
        │  业务请求时注入 Cookie / 读取 cookie_header
        ▼
雪球需登录接口
```

核心原则：

- 浏览器只负责**生成/维护真实设备状态**（真实指纹 `device_id`、JS cookie、`DEVICE_INFO`、浏览器 headers）；
- 登录由**纯协议脚本单次执行**，失败立即结束，不重试；
- 登录态（响应 cookie）必须**落盘**，后续请求从文件读取，不再依赖进程内存。

---

## 2. 核心文件清单

以下路径均相对 `D:\workspace\project\逆向\reverse\`。

### 2.1 入口脚本

| 文件 | 用途 | 常用命令 |
|---|---|---|
| `xq_browser_protocol_once.py` | 用有头 Chrome 导出真实浏览器状态；也可完整走浏览器登录并用协议单次提交 | `python xq_browser_protocol_once.py --export-only` |
| `xq_protocol_with_browser_state_once.py` | **推荐入口**：不启动浏览器，读取本地真实状态，纯协议单次登录并落盘 cookie | `python xq_protocol_with_browser_state_once.py -phone <手机号> -password '<密码>'` |
| `xq_browser_login.py` | 有头 Chrome 自动填表 + 脚本滑块登录（用于创建/刷新真实 profile 或纯浏览器登录兜底） | `python xq_browser_login.py -phone <手机号> -password '<密码>'` |
| `xq_negotiate.py` | 协议原生会话的 ECDH 协商，写入 `xq_device.json`（协议原生模式用） | `python xq_negotiate.py` |
| `xq_session.py` | 统一 Session / headers / 设备状态管理模块（被各协议脚本 import） | 作为库使用，见函数 `prepare_session()` |
| `xq_verify_login.py` | 登录态验证参考脚本（读取 access_token/uid 做 A/B 请求） | `python xq_verify_login.py -token <token> -uid <uid>` |

### 2.2 内部依赖模块

| 文件 | 作用 |
|---|---|
| `wc_try.py` | 单轮极验协议流程（被纯协议登录脚本调用；内部只执行一轮） |
| `gen_w.py` | 极验 w 参数生成实现 |
| `gen_wc.py` | 极验 w-C / 识图 / 轨迹编码实现 |
| `bezier_track.py` | 拟人贝塞尔轨迹 `gen_track_bezier_human()` |
| `xq_crypto.py` | SM4 / SM3 / SM2 ECDH 与 `DEFAULT_KEY` |

### 2.3 浏览器 profile

| 路径 | 说明 |
|---|---|
| `.xq_browser_profile/` | 原始持久化 Chrome profile（真实指纹历史，不要随意删除/覆盖） |
| `.xq_browser_profile_run/` | `xq_browser_protocol_once.py` 每次复制出的 profile 副本，可丢弃 |

---

## 3. 核心使用步骤

### Step 0：环境与前置

- Python 环境已安装：`curl_cffi`、`gmssl`、`pillow`、`playwright`；
- 本机已安装 Chrome（Playwright 使用 `channel="chrome"`）；
- 已存在真实持久化 profile `.xq_browser_profile`；
  - 如果还没有，可以先跑一次有头浏览器登录脚本生成：
    ```powershell
    python xq_browser_login.py -phone <手机号> -password '<密码>'
    ```
    或者用 Playwright 以持久化 `user_data_dir=.xq_browser_profile` 打开过雪球首页。

### Step 1：导出真实浏览器状态（不触发登录/极验）

```powershell
python xq_browser_protocol_once.py --export-only
```

该命令会：

1. 复制 `.xq_browser_profile` → `.xq_browser_profile_run`；
2. 清掉登录态 cookie，重新以有头 Chrome 打开 `https://www.xueqiu.com/`；
3. 等待页面 JS 执行，采集并写入 `xq_browser_state.json`：
   - 全量 cookie：真实指纹 `device_id`、`smidV2`、`Hm_*`、`HMACCOUNT`、`xq_*`、`cookiesu`、`u` 等；
   - localStorage：`DEVICE_INFO`（SM4 解密出 `device_id` + `secret`）、`expires_time`；
   - 真实浏览器 XHR headers（优先 `/snb/provider/*`，其次 `www.xueqiu.com` 同源 XHR）。
4. 不会触发登录与极验。

检查输出中应出现：

```text
[*] DEVICE_INFO 解密: device_id=web... secret=...***
[*] cookie 名称: device_id, smidV2, ...
[*] 浏览器 XHR headers 已保存: ... 项，来源 https://www.xueqiu.com/...
[*] state 已写入: ...\xq_browser_state.json
```

**何时需要重跑 Step 1：**

- `DEVICE_INFO` 的 `expires_time` 超过 48h；
- cookie 过期导致刷新首页/登录失败；
- 换了一个新的真实 profile。

### Step 2：纯协议单次登录（不开浏览器、不重试）

```powershell
python xq_protocol_with_browser_state_once.py `
  -phone <手机号> `
  -password '<密码>' `
  --cookie-out xq_login_cookies.json
```

脚本执行流程：

1. 读取 `xq_browser_state.json`（必要时回退读取 `xq_browser_captured_login.json` 的 headers）；
2. 把真实浏览器 cookies 注入 `curl_cffi.Session(impersonate="chrome152")`；
3. 纯协议 GET 首页一次刷新匿名 `xq` token（保留真实指纹/JS cookie）；
4. 只跑一轮协议极验（w-A/B/拉图/识图/贝塞尔轨迹/w-C）；
   - **若 w-C 失败（`fail` / `forbidden`）：立即结束，不提交登录，不重试；**
5. 极验通过后，用真实 state 组装 `encryptData`，以 `application/x-www-form-urlencoded` **单次** POST `/snb/provider/login`，无 JSON 兜底、无重试；
6. **无论响应成功还是失败，只要收到 HTTP 响应，就把响应 cookie 落盘到 `--cookie-out`（默认 `xq_login_cookies.json`）。**

成功时关键输出：

```text
[4] 登录响应 HTTP 200
[4] Set-Cookie 条数: 7，新/变更 cookie: remember, xq_a_token, xqat, xq_id_token, xq_r_token, xq_is_login, u
[4] 响应 cookie 已落盘: ...\xq_login_cookies.json
[5] error_code=0
[5] 响应解密: {"login_success":true,...}
[5] xq_is_login=1 uid_cookie=set xq_a_token=set
[5] ★ 登录成功
[*] 结束：极验一轮 + 登录一次，未重试
```

> 运行纪律：每次调用只打一次；失败后停止并冷却，不要写循环自动重试。

### Step 3：使用落盘的登录态

`xq_login_cookies.json` 中：

- `cookie_header`：可直接用于 `Cookie` 请求头的完整字符串；
- `cookies`：合并后的完整 cookie 字典；
- `error_code` / `status_code`：本次登录结果；
- `set_cookie_headers` / `response_cookies`：本次响应头下发的原始 Set-Cookie 和变更 cookie。

最小集成示例：

```python
import json
from curl_cffi import requests

with open("xq_login_cookies.json", encoding="utf-8") as f:
    d = json.load(f)

assert d["status_code"] == 200 and d["error_code"] == 0
assert d["cookies"].get("xq_is_login") == "1"

sess = requests.Session(impersonate="chrome152")
sess.headers.update({
    "Cookie": d["cookie_header"],
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                  "(KHTML, like Gecko) Chrome/159.0.0.0 Safari/537.36",
    "Referer": "https://xueqiu.com/",
    "Accept": "application/json, text/plain, */*",
})

r = sess.get("https://stock.xueqiu.com/v5/stock/user/group.json", timeout=15)
print(r.status_code, r.text[:200])
```

（原 `xq_verify_login.py` 是早期验证脚本，依赖 `xq_device.json` 的 `fp_device_id` 和 `-token/-uid` 参数；工程里直接读 `xq_login_cookies.json` 的 `cookie_header` 更简单。）

---

## 4. 落盘文件说明

| 文件 | 由谁生成 | 内容 | 敏感性 |
|---|---|---|---|
| `xq_browser_state.json` | `xq_browser_protocol_once.py --export-only` | `exported_at`、`page_url`、`cookies[]`、`cookie_kv`、`fp_device_id`、`device_id`、`secret`、`local_storage`、`headers`、`headers_source` | **高**（真实设备/会话数据） |
| `xq_browser_captured_login.json` | `xq_browser_protocol_once.py` 完整浏览器流程 | 浏览器拦截到的 `/snb/provider/login` 请求（headers/body） | **高** |
| `xq_login_cookies.json` | `xq_protocol_with_browser_state_once.py` | `saved_at`、`login_url`、`status_code`、`error_code`、`set_cookie_headers`、`response_cookies`、`cookies`、`cookie_header` | **高**（登录态 token） |
| `xq_device.json` | `xq_session.py` / `xq_negotiate.py` | 协议原生会话状态：ECDH `device_id`、`secret`、随机 `fp_device_id`、cookies | **高** |
| `.xq_browser_profile/` | Playwright 持久化 Chrome | 真实浏览器 profile、指纹历史、本地存储 | **高** |
| `.xq_browser_profile_run/` | 导出脚本复制的临时副本 | 本次导出用 profile 副本 | **高**，可删 |
| `xq_browser_fail.png` | 浏览器流程失败截图 | 失败现场截图 | 低/中 |

`xq_login_cookies.json` 字段示例（值已省略）：

```json
{
  "saved_at": 1798524403,
  "login_url": "https://www.xueqiu.com/snb/provider/login",
  "status_code": 200,
  "error_code": 0,
  "set_cookie_headers": ["<7 条原始 Set-Cookie>"],
  "response_cookies": {"xq_is_login": "1", "...": "..."},
  "cookies": {"device_id": "...", "xq_a_token": "...", "...": "..."},
  "cookie_header": "device_id=...; xq_a_token=...; ..."
}
```

---

## 5. 其他可用入口

### 5.1 浏览器完整流程（拦截请求 + 协议单次提交）

```powershell
python xq_browser_protocol_once.py -phone <手机号> -password '<密码>'
```

- 有头 Chrome 完成极验滑块；
- Playwright 在浏览器发 `/snb/provider/login` 前拦截并 `abort()`，不发给服务端；
- 用捕获状态 + 浏览器真实 validate 由协议单次提交；
- 落盘 `xq_browser_captured_login.json` 与 `xq_browser_state.json`。

### 5.2 复用已捕获的浏览器请求

```powershell
python xq_browser_protocol_once.py --from-captured -password '<密码>'
```

不启动浏览器，直接用 `xq_browser_captured_login.json` + `xq_browser_state.json` 单次提交。

### 5.3 协议原生统一会话（学习/旧方式）

```powershell
python xq_negotiate.py
python xq_login.py -phone <手机号> -password '<密码>'
```

- 使用 `xq_device.json` 与 `xq_session.py`；
- `xq_login.py` 内部含多轮重试循环，**工程上不建议直接使用**（风控敏感，失败重试会累积风险）；优先用 `xq_protocol_with_browser_state_once.py`。

---

## 6. 工程化注意事项

1. **敏感文件不要提交 git / 不要外发**：`xq_browser_state.json`、`xq_browser_captured_login.json`、`xq_login_cookies.json`、`xq_device.json`、`.xq_browser_profile*`。
2. **单次尝试原则**：纯协议登录脚本本身没有重试循环；若 w-C 失败或登录返回 20091，按失败结束，人工冷却后再重新执行，不要在业务代码里自动循环调用。
3. **状态有效期**：
   - `DEVICE_INFO` / `secret` 约 48h 过期（看 `expires_time`）；
   - cookie 有各自过期时间；
   - 过期后重新跑 `python xq_browser_protocol_once.py --export-only`；
   - 保持同一 `.xq_browser_profile` 以维持真实设备指纹一致。
4. **并发**：不要并发跑多个登录流程共用同一个 profile / 状态文件；`--export-only` 与纯协议登录应串行。
5. **极验概率性**：即使状态齐全，w-C 仍可能单次 `forbidden`（行为/风控）或 `fail`（答案/缺口距离）；这是单次失败，直接结束即可，不重试。
6. **依赖内部脚本时保持包结构**：`xq_protocol_with_browser_state_once.py` 依赖同目录下的 `wc_try.py`、`gen_w.py`、`gen_wc.py`、`bezier_track.py`、`xq_session.py`、`xq_crypto.py`，工程化时建议整体迁移或封装成一个 package。
