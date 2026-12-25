# -*- coding: utf-8 -*-
"""
雪球极验纯协议全链路（2026-12-18 实测贯通至拉图）
链路: 雪球 gee_test/get → gettype → get.php(w-A) → ajax.php(w-B) → get.php 拉图
w 公式见 gen_w.py 与进度文档二点五节。

w-B 要点（$_CDJC 逆向）：
- 无 RSA 段，纯 AES 段（hcb 编码），key 复用 w-A 的 aeskey（会话级）
- 明文 13+2 字段，偷懒值实测可用（tt=-1、空 md5、rp 用真实值）
- 响应 result=slide 后，拉图接口无 w 直接打
"""
import hashlib
import json
import re
import sys
import time

from curl_cffi import requests

from gen_w import aes_cbc_encrypt, gen_w, hcb

sys.stdout.reconfigure(encoding="utf-8")

XQ_COOKIE = (
    "cookiesu=841791854666654; "
    "device_id=1e29a1a4bd9d0d44d92c0266f439bbb4; "
    "s=bt1667l7ez; "
    "bid=74791fb39b5392b13992e91879d98174_mviv9b13; "
    "is_overseas=0; "
    "xq_a_token=b2ec1d2f21350152eebe1beb71b543eb7520e9fc; "
    "xqat=b2ec1d2f21350152eebe1beb71b543eb7520e9fc; "
    "xq_r_token=33cf12b596af0b9c488d620ddd524f06ceb7edd6; "
    "u=841791854666654"
)
UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/159.0.0.0 Safari/537.36")
XQ_HEADERS = {
    "User-Agent": UA, "Referer": "https://www.xueqiu.com/",
    "Accept": "application/json, text/plain, */*", "Cookie": XQ_COOKIE,
}
GT_HEADERS = {
    "User-Agent": UA, "Accept": "*/*", "Referer": "https://www.xueqiu.com/",
    "Sec-Fetch-Site": "cross-site", "Sec-Fetch-Mode": "no-cors",
    "Sec-Fetch-Dest": "script", "Accept-Language": "zh-CN,zh;q=0.9",
}

md5 = lambda s: hashlib.md5(s.encode()).hexdigest()


def djb2(s: str) -> int:
    h = 5381
    for ch in s:
        h = (h * 33 + ord(ch)) & 0xFFFFFFFF
    return h & 0x7FFFFFFF        # JS: t & ~(1<<31)


def jsonp(text: str):
    m = re.search(r"geetest_\d+\((.*)\)\s*$", text, re.S)
    return json.loads(m.group(1)) if m else None


def gen_w_b(gt: str, challenge: str, aeskey: str, passtime: int = 3417) -> str:
    """w-B：纯 AES 段（无 RSA），key 复用 w-A。偷懒明文实测可用。"""
    zhiwen = "!!".join(["-1"] * 74)
    r = ('{"lang":"zh-cn","type":"fullpage","tt":-1,"light":-1,'
         '"s":"' + md5("") + '","h":"' + md5("") + '","hh":"' + md5("") + '",'
         '"hi":"' + md5(zhiwen) + '",'
         '"vip_order":-1,"ct":-1,"ep":-1,"passtime":' + str(passtime) + ','
         '"rp":"' + md5(gt + challenge + str(passtime)) + '",'
         '"captcha_token":"' + str(djb2(gt + str(djb2("")) + str(djb2("")))) + '",'
         '"tsfq":"xovrayel"}')
    return hcb(aes_cbc_encrypt(r, aeskey))


def main():
    sess = requests.Session(impersonate="chrome152")
    ts = lambda: int(time.time() * 1000)

    # 1. 雪球
    xq = sess.get("https://www.xueqiu.com/snb/provider/gee_test/get",
                  params={"t": str(ts()), "type": "login_pwd",
                          "telephone": "13800138000", "areacode": "", "email": ""},
                  headers=XQ_HEADERS).json()
    gt, challenge = xq["gt"], xq["challenge"]
    print(f"[1] 雪球: gt={gt} challenge={challenge}")

    # 2. w-A 打 get.php
    w_a, aeskey = gen_w({
        "gt": gt, "challenge": challenge, "offline": False, "new_captcha": True,
        "product": "bind", "width": "300px", "bg_color": "#fff",
        "protocol": "https://", "type": "fullpage",
        "static_servers": ["static.geetest.com/"],
        "click": "/static/js/click.3.1.2.js", "beeline": "/static/js/beeline.1.0.1.js",
        "voice": "/static/js/voice.1.2.6.js",
        "fullpage": "/static/js/fullpage.9.2.0-guwyxh.js",
        "slide": "/static/js/slide.7.9.3.js", "geetest": "/static/js/geetest.6.0.9.js",
        "aspect_radio": {"slide": 103, "click": 128, "voice": 128, "beeline": 50},
        "cc": 20, "ww": True, "i": "!!".join(["-1"] * 74),
    })
    b = jsonp(sess.get("https://api.geetest.com/get.php",
                       params={"gt": gt, "challenge": challenge, "lang": "zh-cn",
                               "pt": "0", "client_type": "web", "w": w_a,
                               "callback": f"geetest_{ts()}"},
                       headers=GT_HEADERS).text)
    print(f"[2] get.php: {b['status']} (s={b['data']['s']})")
    api_server = b["data"]["api_server"]

    # 3. w-B 打 ajax.php
    w_b = gen_w_b(gt, challenge, aeskey)
    rb = jsonp(sess.get(f"https://{api_server}/ajax.php",
                        params={"gt": gt, "challenge": challenge, "lang": "zh-cn",
                                "pt": "0", "client_type": "web", "w": w_b,
                                "callback": f"geetest_{ts()}"},
                        headers=GT_HEADERS).text)
    print(f"[3] ajax.php: {rb['data']['result']}")

    # 4. 拉图
    pic = jsonp(sess.get(f"https://{api_server}/get.php",
                         params={"is_next": "true", "type": "slide3", "gt": gt,
                                 "challenge": challenge, "lang": "zh-cn",
                                 "https": "false", "protocol": "https://",
                                 "offline": "false", "product": "embed",
                                 "api_server": api_server, "isPC": "true",
                                 "autoReset": "true", "bg_color": "#fff",
                                 "width": "100%", "callback": f"geetest_{ts()}"},
                         headers=GT_HEADERS).text)
    d = pic if "bg" in pic else pic.get("data", pic)
    print(f"[4] 拉图: bg={d['bg']}")
    print(f"    slice={d['slice']} ypos={d['ypos']} challenge={d['challenge']}")
    print("\n★ 全链路贯通（至拉图）。剩余: w-C 轨迹验证 → validate/seccode")


if __name__ == "__main__":
    main()
