# -*- coding: utf-8 -*-
"""单条链路测试:游客探测(直连) -> iv8 token -> 1 条列表请求
验证:①网络通路(trust_env=False 直连,排除代理层) ②搜索限流是否解除 ③token 链路健康
"""
import json
import time

import requests

from crawler_iv8 import (UA, CITY, LIST_API, HERE, TokenSupplier, ZpClient, Counter, log)


def main():
    # ---- 1. 游客探测(直连) ----
    sup = TokenSupplier()
    t0 = time.time()
    zp = sup._probe_seed()
    log(f"[1] 游客探测 OK({time.time()-t0:.1f}s): code=37 + seed(name={zp['name']})  -> 服务端搜索接口活着")

    # ---- 2. iv8 生成 token ----
    token = sup.generate(zp)
    log(f"[2] iv8 token 生成 OK(len={len(token)})")

    # ---- 3. 一条列表请求(登录 cookie + token,直连) ----
    client = ZpClient(Counter())
    client.token = token
    client.token_born = time.time()
    client._set_token(token)
    from urllib.parse import urlencode
    j = client._request(
        "POST", LIST_API + "?_=" + str(int(time.time() * 1000)),
        headers={**client._common_headers(), "content-type": "application/x-www-form-urlencoded"},
        data={"page": "1", "pageSize": "15", "city": CITY, "query": "java",
              "expectInfo": "", "multiSubway": "", "multiBusinessDistrict": "", "position": "",
              "jobType": "", "salary": "", "experience": "", "degree": "", "industry": "",
              "scale": "", "stage": "", "scene": "1", "encryptExpectId": ""},
    )
    zd = j.get("zpData") or {}
    jobs = zd.get("jobList") or []
    log(f"[3] 列表请求 OK: code={j.get('code')} | {len(jobs)} 条 | resCount={zd.get('resCount')}")
    if jobs:
        log(f"    首条: {jobs[0].get('jobName')} | {jobs[0].get('salaryDesc')} | {jobs[0].get('brandName')}")
        log("\n>>> 结论:链路完全恢复(直连通,限流解除/此前是代理层问题),可以续采")
    elif zd.get("resCount") is None:
        log("\n>>> 结论:仍被软限流(空响应持续)——是服务端搜索限制,继续冷却")
    else:
        log(f"\n>>> 结论:响应异常形态,人工判断: {json.dumps(j, ensure_ascii=False)[:300]}")


if __name__ == "__main__":
    main()
