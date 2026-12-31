# -*- coding: utf-8 -*-
# 对照实验:37 响应的 body zpData.seed vs Set-Cookie 种的 __zp_sseed__ 是否同值
import requests, json

API = "https://www.zhipin.com/wapi/zpgeek/search/joblist.json"
UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"
H = {
    "user-agent": UA,
    "accept": "application/json, text/plain, */*",
    "content-type": "application/x-www-form-urlencoded",
    "origin": "https://www.zhipin.com",
    "referer": "https://www.zhipin.com/web/geek/jobs?query=python&city=101010100",
}
D = {"scene": "1", "query": "python", "city": "101010100", "experience": "", "degree": "",
     "industry": "", "scale": "", "salary": "", "page": "1", "pageSize": "15"}

s = requests.Session()
r = s.post(API, headers=H, data=D, timeout=15)
print("== status:", r.status_code)
print("== body zpData:")
print(json.dumps(r.json().get("zpData"), ensure_ascii=False, indent=2))
print("== 全部响应头:")
for k, v in r.headers.items():
    print(f"    {k}: {v[:200]}")
sc = r.headers.get("set-cookie", "")
print("== Set-Cookie 原文:", sc)
if "__zp_sseed__" in sc:
    import re
    m = re.search(r"__zp_sseed__=([^;]+)", sc)
    print("\n>>> Set-Cookie sseed =", m.group(1))
    body_seed = (r.json().get("zpData") or {}).get("seed")
    print(">>> body seed      =", body_seed)
    print(">>> 两者一致?", m.group(1) == body_seed)
else:
    print("\n>>> 该响应 Set-Cookie 没有 __zp_sseed__")
