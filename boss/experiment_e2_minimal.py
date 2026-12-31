# -*- coding: utf-8 -*-
"""实验 E2:curl_cffi 最小侵入(不传 headers,只传 cookies),让 impersonate 全权模拟指纹"""
import json
import os
import sys

from curl_cffi import requests

HERE = os.path.dirname(os.path.abspath(__file__))
OUT_DIR = os.path.join(HERE, "env_materials")
os.makedirs(OUT_DIR, exist_ok=True)

with open(os.path.join(HERE, "session.json"), encoding="utf-8") as f:
    session = json.load(f)

# cookie 转 dict
cookie_dict = {}
for part in session["cookie"].split(";"):
    if "=" in part:
        k, v = part.strip().split("=", 1)
        cookie_dict[k] = v

PAGE_URL = "https://www.zhipin.com/web/geek/job?query=%E7%88%AC%E8%99%AB&city=101280100"

def try_min(imp, use_cookies=True):
    print(f"\n===== {imp} | 最小头(不带 cookie: {not use_cookies}) =====")
    try:
        kwargs = {"impersonate": imp, "allow_redirects": True, "timeout": 20}
        if use_cookies:
            kwargs["cookies"] = cookie_dict
        r = requests.get(PAGE_URL, **kwargs)
    except Exception as e:
        print("请求异常:", repr(e))
        return None
    is_check = "browser-check" in r.text
    seed = r.cookies.get("__zp_sseed__")
    sname = r.cookies.get("__zp_sname__")
    sts = r.cookies.get("__zp_sts__")
    print(f"状态: {r.status_code} | HTML: {len(r.text)} | 检查页: {is_check} | seed: {bool(seed)} | sname: {sname} | sts: {sts}")
    if seed and sname and sts:
        return {"imp": imp, "seed": seed, "sname": sname, "sts": sts}
    return None

def main():
    for imp in ["chrome131", "chrome", "chrome124", "edge101", "safari184"]:
        got = try_min(imp)
        if got:
            print(f"\n>>> {imp} 最小头模式通过!")
            js_url = f"https://www.zhipin.com/web/passport/zp/security-js/{got['sname']}.js"
            r2 = requests.get(js_url, impersonate=got["imp"], cookies=cookie_dict,
                              headers={"referer": PAGE_URL}, timeout=20)
            print(f"security-js: HTTP {r2.status_code} | len {len(r2.text)} | ABC: {'ABC' in r2.text}")
            if r2.status_code == 200 and len(r2.text) > 100:
                with open(os.path.join(OUT_DIR, "seed.json"), "w", encoding="utf-8") as f:
                    json.dump({"seed": got["seed"], "sname": got["sname"], "sts": got["sts"],
                               "impersonate": got["imp"]}, f, ensure_ascii=False, indent=2)
                with open(os.path.join(OUT_DIR, f"security_js_{got['sname']}.js"), "w", encoding="utf-8") as f:
                    f.write(r2.text)
                print(">>> 成功!产物在 env_materials/")
                return 0
    print("\n!!! 仍未通过")
    return 1

if __name__ == "__main__":
    sys.exit(main())
