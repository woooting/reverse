# -*- coding: utf-8 -*-
"""w-C 全流程试水：全链路 → 拉图下载 → 识图 → 轨迹 → w-C → ajax.php 等 validate"""
import hashlib
import io
import json
import random
import re
import sys
import time

from curl_cffi import requests
from PIL import Image

from gen_w import aes_cbc_encrypt, gen_w, hcb
from gen_wc import bb_el, encode_userresponse, find_gap_x, gen_track, track_to_string, unscramble

sys.stdout.reconfigure(encoding="utf-8")

XQ_COOKIE = ("cookiesu=841791854666654; device_id=1e29a1a4bd9d0d44d92c0266f439bbb4; "
             "s=bt1667l7ez; bid=74791fb39b5392b13992e91879d98174_mviv9b13; is_overseas=0; "
             "xq_a_token=b2ec1d2f21350152eebe1beb71b543eb7520e9fc; "
             "xqat=b2ec1d2f21350152eebe1beb71b543eb7520e9fc; "
             "xq_r_token=33cf12b596af0b9c488d620ddd524f06ceb7edd6; u=841791854666654")
UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/159.0.0.0 Safari/537.36")
XQ_HEADERS = {"User-Agent": UA, "Referer": "https://www.xueqiu.com/",
              "Accept": "application/json, text/plain, */*", "Cookie": XQ_COOKIE}
GT_HEADERS = {"User-Agent": UA, "Accept": "*/*", "Referer": "https://www.xueqiu.com/",
              "Sec-Fetch-Site": "cross-site", "Sec-Fetch-Mode": "no-cors",
              "Sec-Fetch-Dest": "script", "Accept-Language": "zh-CN,zh;q=0.9"}
md5 = lambda s: hashlib.md5(s.encode()).hexdigest()
def djb2(s):
    h = 5381
    for ch in s: h = (h * 33 + ord(ch)) & 0xFFFFFFFF
    return h & 0x7FFFFFFF
def jsonp(t):
    m = re.search(r"geetest_\d+\((.*)\)\s*$", t, re.S)
    return json.loads(m.group(1)) if m else None


def main(phone: str = "13800138000"):
    sess = requests.Session(impersonate="chrome152")
    ts = lambda: int(time.time() * 1000)

    # ==== 链路 1-4（已贯通部分）====
    xq = sess.get("https://www.xueqiu.com/snb/provider/gee_test/get",
                  params={"t": str(ts()), "type": "login_pwd", "telephone": phone,
                          "areacode": "", "email": ""}, headers=XQ_HEADERS).json()
    gt, challenge = xq["gt"], xq["challenge"]
    print(f"[1] challenge={challenge}")

    w_a, aeskey = gen_w({"gt": gt, "challenge": challenge, "offline": False, "new_captcha": True,
        "product": "bind", "width": "300px", "bg_color": "#fff", "protocol": "https://",
        "type": "fullpage", "static_servers": ["static.geetest.com/"],
        "click": "/static/js/click.3.1.2.js", "beeline": "/static/js/beeline.1.0.1.js",
        "voice": "/static/js/voice.1.2.6.js", "fullpage": "/static/js/fullpage.9.2.0-guwyxh.js",
        "slide": "/static/js/slide.7.9.3.js", "geetest": "/static/js/geetest.6.0.9.js",
        "aspect_radio": {"slide": 103, "click": 128, "voice": 128, "beeline": 50},
        "cc": 20, "ww": True, "i": "!!".join(["-1"] * 74)})
    b = jsonp(sess.get("https://api.geetest.com/get.php",
        params={"gt": gt, "challenge": challenge, "lang": "zh-cn", "pt": "0",
                "client_type": "web", "w": w_a, "callback": f"geetest_{ts()}"},
        headers=GT_HEADERS).text)
    c_arr, s_str = b["data"]["c"], b["data"]["s"]
    api_server = b["data"]["api_server"]
    print(f"[2] get.php success (c={c_arr[:3]}... s={s_str})")

    passtime_b = 3417
    r_b = ('{"lang":"zh-cn","type":"fullpage","tt":-1,"light":-1,'
           '"s":"' + md5("") + '","h":"' + md5("") + '","hh":"' + md5("") + '",'
           '"hi":"' + md5("!!".join(["-1"] * 74)) + '",'
           '"vip_order":-1,"ct":-1,"ep":-1,"passtime":' + str(passtime_b) + ','
           '"rp":"' + md5(gt + challenge + str(passtime_b)) + '",'
           '"captcha_token":"' + str(djb2(gt + str(djb2("")) + str(djb2("")))) + '","tsfq":"xovrayel"}')
    rb = jsonp(sess.get(f"https://{api_server}/ajax.php",
        params={"gt": gt, "challenge": challenge, "lang": "zh-cn", "pt": "0",
                "client_type": "web", "w": hcb(aes_cbc_encrypt(r_b, aeskey)),
                "callback": f"geetest_{ts()}"}, headers=GT_HEADERS).text)
    print(f"[3] ajax: {rb['data']['result']}")

    pic = jsonp(sess.get(f"https://{api_server}/get.php",
        params={"is_next": "true", "type": "slide3", "gt": gt, "challenge": challenge,
                "lang": "zh-cn", "https": "false", "protocol": "https://", "offline": "false",
                "product": "embed", "api_server": api_server, "isPC": "true",
                "autoReset": "true", "bg_color": "#fff", "width": "100%",
                "callback": f"geetest_{ts()}"}, headers=GT_HEADERS).text)
    d = pic if "bg" in pic else pic.get("data", pic)
    ch2 = d["challenge"]
    c_arr, s_str = d["c"], d["s"]               # ★ w-C 用拉图下发的新 c/s
    print(f"[4] 拉图: bg={d['bg']} ypos={d['ypos']} ch2={ch2} (c/s 已更新)")

    # ==== 5. 识图 ====
    static = d["static_servers"][0] if d.get("static_servers") else "static.geetest.com/"
    bg_img = Image.open(io.BytesIO(sess.get(f"https://{static}{d['bg']}", headers=GT_HEADERS).content))
    fbg_img = Image.open(io.BytesIO(sess.get(f"https://{static}{d['fullbg']}", headers=GT_HEADERS).content))
    bg_r, fbg_r = unscramble(bg_img), unscramble(fbg_img)
    bg_r.save("gap_bg.png"); fbg_r.save("gap_fullbg.png")
    gap_x = find_gap_x(bg_r, fbg_r)
    print(f"[5] 识图: 图 {bg_img.size} → 缺口 x = {gap_x}")

    # ==== 6. 轨迹 + w-C ====
    gap_x -= 5                                   # 拼图初始偏移 k=5（2026-12-18 浏览器实测校准）
    track = gen_track(gap_x)
    passtime = track[-1][2]
    aa = bb_el(track_to_string(track), c_arr, s_str)
    ur = encode_userresponse(gap_x, ch2)
    # ep.tm：performance.timing 快照（a-u 共 21 字段），锚定当前时刻往前推
    nav = ts() - random.randint(8000, 20000)
    tm = {"a": nav, "b": 0, "c": 0, "d": 0, "e": 0,
          "f": nav + random.randint(1, 5), "g": nav + 10, "h": nav + 35,
          "i": nav + 36, "j": nav + 90, "k": nav + 55, "l": nav + 92,
          "m": nav + 160, "n": nav + 480, "o": nav + 490, "p": nav + 1800,
          "q": nav + 2100, "r": nav + 2120, "s": nav + 3500,
          "t": nav + 3520, "u": nav + 3530}
    rp = md5(gt + ch2[:32] + str(passtime))
    print(f"[6] 轨迹 {len(track)} 点, passtime={passtime}, userresponse={ur}")
    mingwen = json.dumps({"lang": "zh-cn", "userresponse": ur, "passtime": passtime,
                          "imgload": random.randint(100, 300), "aa": aa,
                          "ep": {"v": "7.9.3", "$_BIT": False, "me": True, "tm": tm, "td": -1},
                          "rp": rp},
                         ensure_ascii=False, separators=(",", ":"))
    w_c, key_c = gen_w(json.loads(mingwen))
    print(f"    w-C 长度 {len(w_c)} (key={key_c})")

    # ==== 7. 发包 ====
    rc = jsonp(sess.get(f"https://{api_server}/ajax.php",
        params={"gt": gt, "challenge": ch2, "lang": "zh-cn", "$_BCm": "0",
                "client_type": "web", "w": w_c, "callback": f"geetest_{ts()}"},
        headers=GT_HEADERS).text)
    print(f"[7] w-C 响应: {json.dumps(rc, ensure_ascii=False)[:300]}")
    if rc and rc.get("success") == 1:
        validate = rc["validate"]
        print(f"\n★ w-C 通过！validate={validate}")
        print(f"  geetest_challenge={ch2}")
        print(f"  geetest_validate={validate.split('|')[0]}")
        print(f"  geetest_seccode={validate.split('|')[0]}|jordan")
        return {"xq_geetest": xq.get("xq_geetest", ""), "gt": gt,
                "challenge": ch2, "validate": validate.split("|")[0],
                "seccode": validate.split("|")[0] + "|jordan",
                "cookie": "; ".join(f"{k}={v}" for k, v in sess.cookies.get_dict().items())}


if __name__ == "__main__":
    main()
