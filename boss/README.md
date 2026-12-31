# BOSS直聘 - 广州爬虫岗位采集

全自动采集 BOSS 直聘「广州+爬虫」岗位(JD/薪资/公司规模/地址),导出 Excel。

## 快速开始

```bash
npm install playwright-core   # 首次
node auto_crawl.js            # 全自动采集(约15-20分钟,浏览器自动开/关标签循环)
python export_excel.py        # 导出 Excel
```

**前提**:js-reverse MCP 的 Chrome 已关闭(profile 会被锁);profile 已登录 BOSS 直聘(登录态持久保存在 `~/.cache/chrome-devtools-mcp/chrome-profile`)。

## 文件说明

| 文件 | 作用 |
|------|------|
| `auto_crawl.js` | **主脚本**(Playwright 驱动系统 Chrome):列表刷新 + 详情采集,全自动断点续采 |
| `export_excel.py` | 数据合并 -> `BOSS直聘-广州-爬虫岗位.xlsx` |
| `jobs_all.json` | 218 个职位的列表数据(薪资/公司规模/区域/福利) |
| `detail_auto_results.json` | 详情采集结果(JD/地址/经纬度),增量追加 |
| `detail_failed.json` | code=17 失效条目(职位下线/securityId 过期) |
| `session.json` / `debug_*.json` | 早期纯协议方案调试文件(凭证样本+接口样本) |
| `verify.js` / `test_stoken.js` / `crawl.js` | 纯协议方案实验脚本(受 stoken 窗口限制,仅适合小批量) |
| `inspect_detail.js` / `src_app2.js` | 接口字段分析 + app 源码(49657 模块:stoken 生成逻辑) |

## 逆向结论(风控机制,实验实证)

| 机制 | 结论 |
|------|------|
| `__zp_stoken__` 窗口 | **约 3 分钟/约 5 次请求**,过期返回 `code=37 环境异常` |
| 换新 stoken 的唯一稳定通路 | **重新加载页面**(页面 JS 消费响应下发的 seed 自动轮换) |
| 手动复刻生成(ABC.z) | 已定位 `security-js/<sname>.js` + `new ABC().z(seed, ts+时区修正)`,能生成合法格式 token 但服务端不认(脱离页面加载时机) |
| 必需请求头 | `token`(SSR 渲染的 `window._PAGE.token`,16字符) + `zp_token`(cookie `bst`) + `traceId`,缺头会更快触发 37 |
| `securityId` 时效 | 约 10 分钟~1 小时,过期返回 `code=17 缺少必要参数` -> 采集前重新刷新列表页 |
| 登录态 cookie | `wt2`/`zp_at`(HttpOnly,约10天)+ `bst`/`__zp_stoken__`(风控层) |

### 接口

- **列表**: `POST /wapi/zpgeek/search/joblist.json`(form: page/pageSize/city/query/scene=1),返回职位+公司+福利
- **详情**: `GET /wapi/zpgeek/job/detail.json?securityId=...&lid=<lid>.search.<itemId>`,返回 `postDescription`(JD)/`address`/经纬度/`brandComInfo`

### auto_crawl.js 的工作循环(风控适配核心)

```
循环 {
  开新标签 -> goto 搜索页(页面 JS 自动轮换 stoken)
  等 4.5 秒安顿
  页内连续 fetch 8 条详情(每条间隔 4-6 秒,带完整头)
  关标签 -> 冷却 2.5-4.5 秒 -> 下一批
}
code=37 -> 换新会话重试(自动);code=17 -> 标记失效跳过(自动)
```

## 常见问题

- **启动报"调试端口未就绪/profile 被占用"**:js-reverse 的 Chrome 还开着,先关闭(或重启本机后直接跑本脚本)
- **登录态过期**(约10天):用任意工具打开该 profile 的浏览器,手动登录一次 BOSS 直聘即可
- **换城市/关键词**:改 `auto_crawl.js` 的 `CONFIG.listPages` + 页内函数里的 `city/query`
- **Excel 打开乱码**:用 WPS/Excel 直接打开 xlsx 文件,不要用文本编辑器
