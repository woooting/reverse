# -*- coding: utf-8 -*-
"""
交叉实验:SSR cookie seed(浏览器通道)+ iv8 生成 -> 重放验证
若 code=0:证明 seed 通道无关,旧实验失败主因 = vm 环境质量
若 37:     seed 通道有讲究(body 通道才是给重生成用的)
用法: python iv8_stoken_cross.py <seed> <ts> [tsadj]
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
DATA = {"scene": "1", "query": "python", "city": "101010100", "experience": "", "degree": "",
        "industry": "", "scale": "", "salary": "", "page": "1", "pageSize": "15"}

seed = sys.argv[1]
ts = int(sys.argv[2])
use_tsadj = '--tsadj' in sys.argv  # h() 通道的时区修正:(480 + getTimezoneOffset())*6e4
name = '9deaa428'

print(f"[输入] seed={seed}")
print(f"       ts={ts}  ({'h()式时区修正' if use_tsadj else '原值'})")

# ===== 下载 security-js =====
js_url = f"https://www.zhipin.com/web/common/security-js/{name}.js"
js_code = requests.get(js_url, headers={"user-agent": UA}, timeout=15).text
print(f"[1] security-js 长度: {len(js_code)}")

# ===== iv8 生成 =====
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
html_page = f'<!DOCTYPE html><html><head></head><body><script src="{js_url}"></script></body></html>'
with iv8.JSContext(environment=environment, config={"timezone": "Asia/Shanghai"}) as ctx:
    ctx.expose({"baseURL": security_url, "html": html_page, "headers": [], "resources": {js_url: js_code}}, "snapshot")
    ctx.eval("__iv8__.page.load(__iv8__.data.snapshot)")
    seed_escaped = json.dumps(seed, ensure_ascii=False)
    z_ts = int(ts) + (480 + ctx.eval("new Date().getTimezoneOffset()")) * 60000 if use_tsadj else int(ts)
    token = ctx.eval(f"encodeURIComponent((new window.ABC).z({seed_escaped}, {z_ts}));")
print(f"[2] iv8 token(len={len(str(token))}): {str(token)[:60]}...")

# ===== 登录重放(UA 与 iv8 环境一致 = Chrome124) =====
sess_data = json.load(open(HERE + r'\session.json', encoding='utf-8'))
session = requests.Session()
for part in sess_data['cookie'].split(';'):
    if '=' in part:
        k, v = part.strip().split('=', 1)
        session.cookies.set(k, v, domain='.zhipin.com')
session.cookies.set("__zp_stoken__", str(token))
H2 = dict(HEADERS)
H2["user-agent"] = UA
H2["referer"] = sess_data['referer']
H2["token"] = sess_data['token']
H2["zp_token"] = sess_data['zp_token']
H2["traceid"] = 'F-' + quote(__import__('random').random().hex()[2:24])
resp = session.post(API_URL, headers=H2, data=DATA, timeout=15)
payload = resp.json()
print(f"[3] code={payload.get('code')}  message={payload.get('message')}")
if payload.get("code") == 0:
    jobs = (payload.get("zpData") or {}).get("jobList") or []
    print(f"    成功!{len(jobs)} 个职位")
    print("\n>>> SSR seed + iv8 也通关 -> seed 通道无关,环境决定论成立")
else:
    print(f"    失败: {json.dumps(payload, ensure_ascii=False)[:300]}")
    print("\n>>> SSR seed + iv8 不过 -> seed 通道有讲究(body 通道才是重生成通道)")
