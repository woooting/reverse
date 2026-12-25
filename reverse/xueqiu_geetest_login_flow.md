# 雪球登录极验验证码链路梳理

> 日期：2026-12-18
> 场景：雪球手机号+密码登录，触发极验验证码（截图里是拼图拖动滑块）

## 一句话结论

雪球登录用的是**极验 3 旧版 fullpage**（`fullpage.9.2.0-guwyxh.js` / `geetest.6.0.9.js`），不是极验 4 也不是 WAF JS 挑战页。
真正的反爬点在极验的两个（实际三个）`w` 加密参数 + 轨迹校验，`w` 是浏览器里极验 SDK 现场算出来的，不是接口返回的。

## 入口：雪球后端发参数

```
GET https://www.xueqiu.com/snb/provider/gee_test/get?t=<ms>&type=login_pwd&telephone=<手机号>&areacode=&email=
```

返回：

```json
{
  "gt": "b68f7c51ff1ee91cad5ece5b8a1c9a56",
  "challenge": "2185a1cbde556515cf2294a034f2f45c",
  "success": 1,
  "new_captcha": true,
  "available": 1,
  "xq_geetest": "<长 hex 串，雪球侧加密的极验参数，登录提交时可能回传>"
}
```

| 字段 | 含义 |
|---|---|
| `gt` | 极验 captcha_id（雪球场景固定值） |
| `challenge` | 一次性随机串，服务端记录，防重放；每次请求换新 |
| `available: 1` | 该账号/手机号需要过极验 |
| `xq_geetest` | 雪球自己加密的极验参数串（hex），需单独逆向雪球前端确认用法 |

复现脚本：`reverse/xueqiu_gee_test_get.py`（curl_cffi，`impersonate="chrome152"`，实测 HTTP/2，200 返回上面的 JSON）。

## 极验 SDK 侧完整链路（真实抓包整理）

| # | 请求 | 作用 | 响应关键字段 |
|---|---|---|---|
| 1 | `GET api.geetest.com/get.php?gt=&challenge=&lang=zh-cn&pt=0&client_type=web&w=<长串 A>&callback=geetest_<ts>` | 初始化会话，**第 1 个 w** | `s=69506d6f`、`c`、`theme`、`api_server=api.geevisit.com` |
| 2 | `GET api.geetest.com/gettype.php?gt=&callback=geetest_<ts>` | 查 SDK 版本和各类型脚本路径 | `type=fullpage`，`fullpage: /static/js/fullpage.9.2.0-guwyxh.js`，`geetest: /static/js/geetest.6.0.9.js`，`slide: /static/js/slide.7.9.3.js` |
| 3 | `GET api.geevisit.com/ajax.php?gt=&challenge=&lang=zh-cn&pt=0&client_type=web&w=<长串 B>&callback=geetest_<ts>` | **第 2 个 w**，判定验证类型 | `{"status": "success", "data": {"result": "slide"}}` |
| 4 | `GET api.geevisit.com/get.php?is_next=true&type=slide3&gt=&challenge=&lang=zh-cn&https=false&protocol=https%3A%2F%2F&offline=false&product=embed&api_server=api.geevisit.com&isPC=true&autoReset=true&bg_color=%23fff&width=100%25&callback=geetest_<ts>` | 拉验证码图片与参数 | 见下 |
| 5 | （待补）拖动完成后的验证请求 | **第 3 个 w**，含轨迹坐标 | 应返回 `validate` / `seccode` |

### #4 响应要点

```json
{
  "gt": "b68f7c51ff1ee91cad5ece5b8a1c9a56",
  "challenge": "fe303cf14face13f9e4007f3a3068411bi",
  "id": "afe303cf14face13f9e4007f3a3068411",
  "bg": "pictures/gt/b9694f3e8/bg/046366f2d.jpg",
  "fullbg": "pictures/gt/b9694f3e8/b9694f3e8.jpg",
  "slice": "pictures/gt/b9694f3e8/slice/046366f2d.png",
  "ypos": 49,
  "type": "multilink",
  "version": "6.0.9",
  "s": "324a4145",
  "api_server": "https://api.geevisit.com/",
  "gct_path": "/static/js/gct.b71a9027509bc6bcfef9fc6a196424f5.js"
}
```

- `challenge` 末尾多了 `bi` 后缀（极验 6.0.9 的校验位），最终提交 `geetest_challenge` 用带后缀的值。
- ~~`s` 是加密 `w` 的 key 派生材料~~ **旧推断已推翻**（2026-12-18）：w-A 的 AES key 是 SDK 随机生成（`te()`），与 `s` 无关；纯协议生成 w 不带 `s` 实测 get.php 返回 success。`s`/`c` 是极验会话标记，后续 w-B/w-C 是否引用待分析。
- `type: multilink` + `bg`/`fullbg`/`slice` + `ypos` 对应截图里的拼图拖动滑块。
- 图片资源从 `static.geetest.com/` 或 `static.geevisit.com/` 加载（拼 `bg`/`slice` 前要拼域名）。
- 都是 JSONP（`callback=geetest_<ts>`），`Sec-Fetch-Dest: script`，抓包时按域名过滤会漏掉。

## w 参数详解

`w` 是极验 SDK 在浏览器里生成的加密票据（AES/RSA 加密后的自定义字符集串，含 `(` `)` 等，约 2KB），每次请求内容不同：

| w | 出现位置 | 加密明文大致内容 | 用途 |
|---|---|---|---|
| w-A | `get.php`（初始化） | `gt`、`challenge`、客户端环境信息（UA/屏幕/插件等）、随机串 | 建立会话，换回 `s`、`c` |
| w-B | `ajax.php`（第一次） | 会话数据 + 更多环境信息 | 判定验证类型，返回 `slide` |
| w-C | 拖动完成后验证请求（待抓包确认） | 滑块轨迹/坐标、时间戳、challenge 等 | 核心校验，通过后发 `validate` / `seccode` |

难点：
- `w` 不可复用，和 `challenge`、`s` 绑定，每次验证都要重新生成。
- 轨迹行为检测（匀速直线、瞬移、完美曲线会判异常）。
- 环境检测：headless 浏览器特征、`navigator.webdriver`、WebGL/canvas 指纹、CDP 痕迹。

## 已排除的项

- `gcaptcha4.geetest.com/load?captcha_id=&challenge=...` → `code: -50103, not captcha` ⇒ 不是极验 4，是极验 3 旧版。
- 手动用 `curl_cffi` 调 `gettype.php` / `get.php`（不带 `w`）也能返回 `success` 和 `s`（`reverse/xueqiu_gee_test_get.py` 之后的探测），但不带 `w` 拿不到验证码。

## 下一步

1. 补抓 **拖动完成后的验证请求**（在抓包里搜 `validate` 或第二条 `ajax.php`），确认 w-C 结构和响应里的 `validate` / `seccode`。
2. 下载 `static.geetest.com/static/js/fullpage.9.2.0-guwyxh.js`、`geetest.6.0.9.js`、`gct.b71a...js` 到 `reverse/`，定位 `w` 的加密函数（AES key 派生、明文 JSON 结构）。
3. 确认雪球登录提交接口需要回传哪些字段：`geetest_challenge` / `geetest_validate` / `geetest_seccode` / `w` / `xq_geetest`。
4. 对抗方案选型：
   - A. 真实有头 Chrome + CDP（让 SDK 自己算 w）+ OpenCV 找缺口 + 拟人轨迹（开发快）
   - B. 纯逆向 w（最彻底，全 curl_cffi）
   - C. 打码平台识图 + 方案 B 的 w 生成（批量）

## 相关文件

- `reverse/xueqiu_gee_test_get.py` — 雪球 `gee_test/get` 的 curl_cffi 复现脚本
