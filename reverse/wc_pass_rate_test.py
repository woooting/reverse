# -*- coding: utf-8 -*-
"""W-C 贝塞尔轨迹通过率测试：只打极验 w-C 校验，不调用雪球登录接口。

每轮测试：
1. 请求雪球 /snb/provider/gee_test/get 拿一组全新的真实 gt/challenge（挑战一次性，不能复用）；
2. w-A get.php -> w-B ajax.php -> get.php(is_next slide3) 拉取滑块题；
3. 识图找缺口，用 gen_track_bezier_human 生成新的随机贝塞尔轨迹；
4. 构造 w-C 并调用极验 ajax.php 做 w-C 校验；
5. 重复 10 次，统计 success / fail / forbidden 次数和 score。

全程不调用 /snb/provider/login，不触发雪球登录校验。
"""
import argparse
import hashlib
import io
import json
import random
import re
import sys
import time
from pathlib import Path

sys.path.insert(0, ".")
sys.stdout.reconfigure(encoding="utf-8")

from curl_cffi import requests
from PIL import Image

import xq_session
from bezier_track import gen_track_bezier_human
from gen_w import aes_cbc_encrypt, gen_w, hcb
from gen_wc import bb_el, encode_userresponse, find_gap_x, track_to_string, unscramble

BASE_DIR = Path(__file__).resolve().parent
STATE_FILE = BASE_DIR / "xq_browser_state.json"
CAPTURE_FILE = BASE_DIR / "xq_browser_captured_login.json"

md5 = lambda s: hashlib.md5(s.encode()).hexdigest()


def ts():
    return int(time.time() * 1000)


def djb2(s):
    h = 5381
    for ch in s:
        h = (h * 33 + ord(ch)) & 0xFFFFFFFF
    return h & 0x7FFFFFFF


def jsonp(t):
    m = re.search(r"geetest_\d+\((.*)\)\s*$", t, re.S)
    return json.loads(m.group(1)) if m else None


def build_session():
    state = json.loads(STATE_FILE.read_text(encoding="utf-8"))
    captured = {}
    if CAPTURE_FILE.exists():
        try:
            captured = json.loads(CAPTURE_FILE.read_text(encoding="utf-8"))
        except Exception:
            captured = {}

    sess = requests.Session(impersonate="chrome152")
    for c in state["cookies"]:
        try:
            sess.cookies.set(
                c["name"], c["value"],
                domain=c.get("domain", ".xueqiu.com"),
                path=c.get("path", "/"),
            )
        except Exception:
            pass

    skip = {
        "host", "content-length", "cookie", "content-type",
        "connection", "accept-encoding",
        "sec-fetch-site", "sec-fetch-mode", "sec-fetch-dest", "sec-fetch-user",
        "upgrade-insecure-requests", "priority",
    }
    raw = state.get("headers") or captured.get("headers") or {}
    xq_headers = {}
    for k, v in raw.items():
        if k.startswith(":") or k.lower() in skip:
            continue
        xq_headers[k] = v
    if not any(k.lower() == "origin" for k in xq_headers):
        xq_headers["Origin"] = "https://www.xueqiu.com"

    return sess, state, xq_headers


def fetch_slide(sess, api_server, gt, challenge, gt_headers):
    """拉图并识图，返回 (d, ch2, c_arr, s_str, gap_x, gap, size)。"""
    pic = jsonp(sess.get(
        f"https://{api_server}/get.php",
        params={"is_next": "true", "type": "slide3", "gt": gt, "challenge": challenge,
                "lang": "zh-cn", "https": "false", "protocol": "https://", "offline": "false",
                "product": "embed", "api_server": api_server, "isPC": "true",
                "autoReset": "true", "bg_color": "#fff", "width": "100%",
                "callback": f"geetest_{ts()}"},
        headers=gt_headers, timeout=20,
    ).text)
    if not pic:
        raise RuntimeError("get.php(is_next) 返回空")
    d = pic if "bg" in pic else pic.get("data", pic)
    if "bg" not in d:
        raise RuntimeError(f"拉图响应异常: {str(d)[:300]}")
    ch2 = d["challenge"]
    c_arr, s_str = d["c"], d["s"]
    static = d["static_servers"][0] if d.get("static_servers") else "static.geetest.com/"
    bg_img = Image.open(io.BytesIO(
        sess.get(f"https://{static}{d['bg']}", headers=gt_headers, timeout=20).content))
    fbg_img = Image.open(io.BytesIO(
        sess.get(f"https://{static}{d['fullbg']}", headers=gt_headers, timeout=20).content))
    bg_r, fbg_r = unscramble(bg_img), unscramble(fbg_img)
    gap_x = find_gap_x(bg_r, fbg_r)
    return d, ch2, c_arr, s_str, gap_x, gap_x - 5, bg_img.size


def build_slide_wc(gt, ch2, gap, c_arr, s_str):
    """生成一条随机贝塞尔轨迹对应的 w-C，返回 (w_c, track, passtime)。"""
    track = gen_track_bezier_human(int(gap))
    passtime = track[-1][2]
    aa = bb_el(track_to_string(track), c_arr, s_str)
    ur = encode_userresponse(gap, ch2)

    nav = ts() - random.randint(8000, 20000)
    tm = {
        "a": nav, "b": 0, "c": 0, "d": 0, "e": 0,
        "f": nav + random.randint(1, 5), "g": nav + 10, "h": nav + 35,
        "i": nav + 36, "j": nav + 90, "k": nav + 55, "l": nav + 92,
        "m": nav + 160, "n": nav + 480, "o": nav + 490, "p": nav + 1800,
        "q": nav + 2100, "r": nav + 2120, "s": nav + 3500,
        "t": nav + 3520, "u": nav + 3530,
    }
    rp = md5(gt + ch2[:32] + str(passtime))
    mingwen = {
        "lang": "zh-cn", "userresponse": ur, "passtime": passtime,
        "imgload": random.randint(100, 300), "aa": aa,
        "ep": {"v": "7.9.3", "$_BIT": False, "me": True, "tm": tm, "td": -1},
        "rp": rp,
    }
    w_c, _key_c = gen_w(json.loads(json.dumps(mingwen, ensure_ascii=False, separators=(",", ":"))))
    return w_c, track, passtime


def one_attempt(sess, xq_headers, gt_headers, phone):
    """完整跑一轮：新 challenge -> w-A -> w-B -> 拉图 -> 新轨迹 -> w-C。"""
    xq = sess.get(
        "https://www.xueqiu.com/snb/provider/gee_test/get",
        params={"t": str(ts()), "type": "login_pwd", "telephone": phone,
                "areacode": "", "email": ""},
        headers=xq_headers, timeout=20,
    ).json()
    if "gt" not in xq or "challenge" not in xq:
        raise RuntimeError(f"gee_test/get 未返回 gt/challenge: {str(xq)[:300]}")
    gt, challenge = xq["gt"], xq["challenge"]

    w_a, aeskey = gen_w({
        "gt": gt, "challenge": challenge, "offline": False, "new_captcha": True,
        "product": "bind", "width": "300px", "bg_color": "#fff", "protocol": "https://",
        "type": "fullpage", "static_servers": ["static.geetest.com/"],
        "click": "/static/js/click.3.1.2.js", "beeline": "/static/js/beeline.1.0.1.js",
        "voice": "/static/js/voice.1.2.6.js", "fullpage": "/static/js/fullpage.9.2.0-guwyxh.js",
        "slide": "/static/js/slide.7.9.3.js", "geetest": "/static/js/geetest.6.0.9.js",
        "aspect_radio": {"slide": 103, "click": 128, "voice": 128, "beeline": 50},
        "cc": 20, "ww": True, "i": "!!".join(["-1"] * 74),
    })
    b = jsonp(sess.get(
        "https://api.geetest.com/get.php",
        params={"gt": gt, "challenge": challenge, "lang": "zh-cn", "pt": "0",
                "client_type": "web", "w": w_a, "callback": f"geetest_{ts()}"},
        headers=gt_headers, timeout=20,
    ).text)
    if not b or "data" not in b:
        raise RuntimeError(f"get.php 失败: {str(b)[:300]}")
    api_server = b["data"]["api_server"]

    passtime_b = 3417
    r_b = ('{"lang":"zh-cn","type":"fullpage","tt":-1,"light":-1,'
           '"s":"' + md5("") + '","h":"' + md5("") + '","hh":"' + md5("") + '",'
           '"hi":"' + md5("!!".join(["-1"] * 74)) + '",'
           '"vip_order":-1,"ct":-1,"ep":-1,"passtime":' + str(passtime_b) + ','
           '"rp":"' + md5(gt + challenge + str(passtime_b)) + '",'
           '"captcha_token":"' + str(djb2(gt + str(djb2("")) + str(djb2("")))) + '","tsfq":"xovrayel"}')
    rb = jsonp(sess.get(
        f"https://{api_server}/ajax.php",
        params={"gt": gt, "challenge": challenge, "lang": "zh-cn", "pt": "0",
                "client_type": "web", "w": hcb(aes_cbc_encrypt(r_b, aeskey)),
                "callback": f"geetest_{ts()}"},
        headers=gt_headers, timeout=20,
    ).text)
    if not rb or rb.get("data", {}).get("result") != "slide":
        raise RuntimeError(f"w-B 未返回 slide: {str(rb)[:300]}")

    d, ch2, c_arr, s_str, gap_x, gap, size = fetch_slide(sess, api_server, gt, challenge, gt_headers)
    w_c, track, passtime = build_slide_wc(gt, ch2, gap, c_arr, s_str)
    rc = jsonp(sess.get(
        f"https://{api_server}/ajax.php",
        params={"gt": gt, "challenge": ch2, "lang": "zh-cn", "$_BCm": "0",
                "client_type": "web", "w": w_c, "callback": f"geetest_{ts()}"},
        headers=gt_headers, timeout=20,
    ).text)
    ok = bool(rc and rc.get("success") == 1)
    return {
        "gt": gt, "challenge": challenge, "ch2": ch2,
        "size": size, "gap_x": gap_x, "gap": gap,
        "points": len(track), "passtime": passtime,
        "success": ok,
        "message": (rc or {}).get("message", ""),
        "score": (rc or {}).get("score"),
        "validate": (rc or {}).get("validate", ""),
    }


def main():
    ap = argparse.ArgumentParser(description="W-C 贝塞尔曲线通过率测试（不调用雪球登录）")
    ap.add_argument("-phone", default="13800138000", help="gee_test/get 的 telephone 参数")
    ap.add_argument("--attempts", type=int, default=10, help="w-C 测试次数（默认 10）")
    ap.add_argument("--interval", type=float, default=0.8, help="每轮之间间隔秒数（默认 0.8）")
    args = ap.parse_args()

    sess, state, xq_headers = build_session()
    gt_headers = xq_session.geetest_headers()
    log = lambda *a: print(*a, flush=True)

    # 首页刷新一次，保证匿名 xq token 有效（保留真实浏览器 cookie，不涉及登录）
    r = sess.get("https://www.xueqiu.com/", headers=xq_session.home_headers(), timeout=20)
    log(f"[0] 首页刷新 HTTP {r.status_code}，cookie: {', '.join(sess.cookies.get_dict().keys())}")
    if r.status_code != 200:
        raise RuntimeError(f"首页刷新失败 HTTP {r.status_code}")

    results = []
    for i in range(1, args.attempts + 1):
        try:
            res = one_attempt(sess, xq_headers, gt_headers, args.phone)
        except Exception as ex:
            log(f"[{i}/{args.attempts}] 异常: {ex}，停止")
            break
        results.append(res)
        validate = res["validate"]
        log(f"[{i}/{args.attempts}] challenge={res['challenge'][:8]}... ch2尾={res['ch2'][-4:]} "
            f"图={res['size']} 缺口x={res['gap_x']} u={res['gap']} "
            f"轨迹={res['points']}点 passtime={res['passtime']} "
            f"-> success={1 if res['success'] else 0} message={res['message']} score={res['score']}"
            + (f" validate={validate[:12]}..." if validate else ""))
        if i < args.attempts and args.interval > 0:
            time.sleep(args.interval)

    if not results:
        log("没有完成任何一轮测试")
        return

    succ = sum(1 for r in results if r["success"])
    fail = sum(1 for r in results if not r["success"] and r["message"] == "fail")
    forbid = sum(1 for r in results if not r["success"] and r["message"] == "forbidden")
    other = len(results) - succ - fail - forbid
    log("\n===== w-C 结果统计 =====")
    log(f"总次数: {len(results)}  success={succ}  fail={fail}  forbidden={forbid}  other={other}")
    log(f"通过率: {succ}/{len(results)} = {succ / len(results) * 100:.1f}%")
    log(f"score 列表: {[r['score'] for r in results if r['success']]}")


if __name__ == "__main__":
    main()
