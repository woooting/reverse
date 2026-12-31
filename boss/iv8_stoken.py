# -*- coding: utf-8 -*-
"""
iv8 版 __zp_stoken__ 生成(参考 HanZzzzz000/iv8 examples/zp_stoken.py 流程)
流程:
  1. requests POST joblist(不带登录) -> 期待 code=37 + zpData.seed/name/ts
  2. 下载 /web/common/security-js/{name}.js
  3. iv8:location 伪装 security-check.html?seed=..., canvas 指纹用本机真值回放
  4. z(seed, ts) -> __zp_stoken__ -> 重放 -> 期待 code=0
"""
import json
import sys
from urllib.parse import quote

import requests
import iv8

HERE = r'D:\git-project\逆向\boss'

API_URL = "https://www.zhipin.com/wapi/zpgeek/search/joblist.json"
UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"

HEADERS = {
    "user-agent": UA,
    "accept": "application/json, text/plain, */*",
    "content-type": "application/x-www-form-urlencoded",
    "origin": "https://www.zhipin.com",
    "referer": "https://www.zhipin.com/web/geek/jobs?query=python&city=101010100",
}
DATA = {
    "scene": "1", "query": "python", "city": "101010100",
    "experience": "", "degree": "", "industry": "", "scale": "",
    "salary": "", "page": "1", "pageSize": "15",
}

session = requests.Session()

# ===== 1. 首次请求,触发 code=37 =====
print("[1] POST joblist (无 cookie) ...")
resp = session.post(API_URL, headers=HEADERS, data=DATA, timeout=15)
payload = resp.json()
print(f"    code={payload.get('code')}  message={payload.get('message')}")
print(f"    zpData keys: {list((payload.get('zpData') or {}).keys())[:20]}")

zp = payload.get("zpData") or {}
seed, name, ts = zp.get("seed"), zp.get("name"), zp.get("ts")
if not seed:
    print("    !! 37 响应 body 没有 seed 三件套,方案需要改(看 Set-Cookie)")
    print("    resp headers set-cookie:", resp.headers.get("set-cookie"))
    print("    body:", json.dumps(payload, ensure_ascii=False)[:600])
    sys.exit(1)
print(f"[2] seed={seed[:20]}... name={name} ts={ts}")

# ===== 3. 下载 security-js =====
js_url = f"https://www.zhipin.com/web/common/security-js/{name}.js"
print(f"[3] 下载 {js_url}")
js_code = session.get(js_url, headers={"user-agent": UA}, timeout=15).text
print(f"    JS 长度: {len(js_code)}  头40字符: {js_code[:40]!r}")
if len(js_code) < 1000 or '<html' in js_code[:200].lower():
    print("    !! 下载异常,尝试旧路径 /web/passport/zp/security-js/")
    js_url = f"https://www.zhipin.com/web/passport/zp/security-js/{name}.js"
    js_code = session.get(js_url, headers={"user-agent": UA}, timeout=15).text
    print(f"    旧路径 JS 长度: {len(js_code)}")

# ===== 4. iv8 计算 token =====
print("[4] iv8 计算 __zp_stoken__ ...")

# 本机真实 canvas 指纹(2026-12-30 从真实页面 hook 截获)
try:
    with open(HERE + r'\env_materials\fingerprint.json', 'r', encoding='utf-8') as f:
        fp = json.load(f)
    my_png = fp['dataUrl']
    print(f"    使用本机真值 PNG({len(my_png)} 字符)作为 canvas 指纹")
except Exception as e:
    print(f"    本机指纹不可用({e}),改用 iv8 默认 canvas")
    my_png = None

security_url = f"https://www.zhipin.com/web/common/security-check.html?seed={quote(seed)}&name={name}&ts={ts}&callbackUrl=&srcReferer"

environment = {
    "location": {
        "href": security_url,
        "origin": "https://www.zhipin.com",
        "protocol": "https:",
        "host": "www.zhipin.com",
        "hostname": "www.zhipin.com",
        "port": "",
        "pathname": "/web/common/security-check.html",
        "search": "?" + security_url.split("?", 1)[1],
        "hash": ""
    },
    "window": {"origin": "https://www.zhipin.com"},
}
if my_png:
    environment["canvas"] = {"fingerprint": {"toDataURL": {"png": my_png}}}

html_page = f"""<!DOCTYPE html>
<html><head></head><body>
<script src="{js_url}"></script>
</body></html>"""

with iv8.JSContext(environment=environment, config={"timezone": "Asia/Shanghai"}) as ctx:
    ctx.expose({
        "baseURL": environment["location"]["href"],
        "html": html_page,
        "headers": [],
        "resources": {js_url: js_code},
    }, "snapshot")
    ctx.eval("__iv8__.page.load(__iv8__.data.snapshot)")

    seed_escaped = json.dumps(seed, ensure_ascii=False)
    token = ctx.eval(f"encodeURIComponent((new window.ABC).z({seed_escaped}, {int(ts)}));")

print(f"    token={str(token)[:60]}...  (len={len(str(token))})")

# ===== 5. 带 token + 登录 cookie 重放 =====
# ⚠️ 关键约束(2026-12-30 实验矩阵结论):
#   重放请求的 user-agent 必须与 iv8 environment 的 UA 一致(= token 内嵌 UA),
#   否则 code=37。本脚本两侧统一用 TOKEN_UA(Chrome 124)。
#   若要用真实 Chrome 159 UA,须同步覆盖 iv8 environment.navigator.userAgent(未验证)。
print("[5] 携带 __zp_stoken__ + 登录凭证重新请求 ...")
import time
sess_data = json.load(open(HERE + r'\session.json', encoding='utf-8'))
for part in sess_data['cookie'].split(';'):
    if '=' in part:
        k, v = part.strip().split('=', 1)
        if '--no-bst' in sys.argv and k == 'bst':
            print('    (跳过 bst cookie)')
            continue
        session.cookies.set(k, v, domain='.zhipin.com')
session.cookies.set("__zp_stoken__", str(token))
HEADERS2 = dict(HEADERS)
HEADERS2["user-agent"] = sess_data['userAgent']
if '--ua124' in sys.argv:
    HEADERS2["user-agent"] = UA  # 与 iv8 token 环境一致(Chrome 124)
HEADERS2["referer"] = sess_data['referer']
HEADERS2["token"] = sess_data['token']
HEADERS2["zp_token"] = sess_data['zp_token']
HEADERS2["traceid"] = 'F-' + quote(__import__('random').random().hex()[2:24])
resp2 = session.post(API_URL, headers=HEADERS2, data=DATA, timeout=15)
payload2 = resp2.json()
print(f"    code={payload2.get('code')}  message={payload2.get('message')}")

if payload2.get("code") == 0:
    jobs = (payload2.get("zpData") or {}).get("jobList") or []
    print(f"    成功!获取到 {len(jobs)} 个职位")
    for j in jobs[:5]:
        print(f"      - {j.get('jobName')} | {j.get('salaryDesc')} | {j.get('brandName')}")
    print("\n>>> ====== iv8 补环境闭环达成!======")
else:
    print(f"    返回: {json.dumps(payload2, ensure_ascii=False)[:400]}")
