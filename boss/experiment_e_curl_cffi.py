# -*- coding: utf-8 -*-
"""实验 E:curl_cffi(TLS/HTTP2 指纹伪装成 Chrome)拿 SSR seed
   node fetch 因 TLS 指纹被 browser-check 门拦截 -> 换 Chrome 指纹重试
   成功则顺带下载 security-js 原文,存 env_materials/
"""
import json
import os
import sys

from curl_cffi import requests

HERE = os.path.dirname(os.path.abspath(__file__))
OUT_DIR = os.path.join(HERE, "env_materials")
os.makedirs(OUT_DIR, exist_ok=True)

with open(os.path.join(HERE, "session.json"), encoding="utf-8") as f:
    session = json.load(f)
COOKIE = session["cookie"]
UA = session["userAgent"]

PAGE_URL = "https://www.zhipin.com/web/geek/job?query=%E7%88%AC%E8%99%AB&city=101280100"

def try_impersonate(imp):
    print(f"\n===== impersonate={imp} =====")
    try:
        r = requests.get(
            PAGE_URL,
            impersonate=imp,
            headers={
                "accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,image/webp,*/*;q=0.8",
                "accept-language": "zh-CN,zh;q=0.9",
                "cookie": COOKIE,
                "referer": "https://www.zhipin.com/",
                "user-agent": UA,
            },
            allow_redirects=True,
            timeout=20,
        )
    except Exception as e:
        print("请求异常:", e)
        return None

    is_check_page = "browser-check" in r.text
    # curl_cffi 自动收集 set-cookie 到 r.cookies
    seed = r.cookies.get("__zp_sseed__")
    sname = r.cookies.get("__zp_sname__")
    sts = r.cookies.get("__zp_sts__")
    print(f"状态: {r.status_code} | HTML长度: {len(r.text)} | 检查页: {'是' if is_check_page else '否'}")
    print(f"seed: {seed and (seed[:20] + '...')} | sname: {sname} | sts: {sts}")
    if seed and sname and sts:
        return {"imp": imp, "seed": seed, "sname": sname, "sts": sts, "text": r.text}
    return None

def main():
    # 依次尝试不同 Chrome 版本指纹
    for imp in ["chrome", "chrome131", "chrome124"]:
        got = try_impersonate(imp)
        if got:
            print(f"\n>>> {imp} 通过!下载 security-js")
            js_url = f"https://www.zhipin.com/web/passport/zp/security-js/{got['sname']}.js"
            r2 = requests.get(
                js_url,
                impersonate=got["imp"],
                headers={
                    "accept": "*/*",
                    "accept-language": "zh-CN,zh;q=0.9",
                    "cookie": COOKIE,
                    "referer": PAGE_URL,
                    "user-agent": UA,
                },
                timeout=20,
            )
            print(f"security-js: HTTP {r2.status_code} | 长度 {len(r2.text)} | 含ABC: {'ABC' in r2.text}")
            if r2.status_code == 200 and len(r2.text) > 100:
                with open(os.path.join(OUT_DIR, "seed.json"), "w", encoding="utf-8") as f:
                    json.dump({
                        "seed": got["seed"], "sname": got["sname"], "sts": got["sts"],
                        "impersonate": got["imp"], "capturedAt": 0,
                    }, f, ensure_ascii=False, indent=2)
                js_path = os.path.join(OUT_DIR, f"security_js_{got['sname']}.js")
                with open(js_path, "w", encoding="utf-8") as f:
                    f.write(r2.text)
                print(f">>> 纯协议(TLS伪装)拿 seed + security-js 成功!产物在 env_materials/")
                print(f"    tsAdj = {int(got['sts'])} (东八区)")
                return 0
    print("\n!!! 所有指纹版本均未拿到 seed")
    return 1

if __name__ == "__main__":
    sys.exit(main())
