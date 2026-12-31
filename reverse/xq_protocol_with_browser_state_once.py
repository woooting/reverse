# -*- coding: utf-8 -*-
"""纯协议单次登录（不启动浏览器）：本地注入真实浏览器状态，极验/登录都只走一次，失败不重试。

真实状态来源（本地文件，不打开浏览器）：
- xq_browser_state.json：真实指纹 cookie device_id、smidV2/Hm_*/HMACCOUNT 等 JS cookie、
  localStorage DEVICE_INFO 解出的 ECDH device_id + secret、匿名会话 cookie
- xq_browser_captured_login.json：真实浏览器登录请求的 headers（用于对齐 xueqiu API 请求头）

流程：
1. 将真实 cookie 注入 curl_cffi Session；用纯协议 GET 首页一次刷新匿名 xq token
   （保留 device_id / smidV2 / Hm_* 等真实浏览器信号，不开浏览器）。
2. 只跑一轮协议极验 w-A/B/识图/贝塞尔轨迹/w-C；失败立即结束，不重试。
3. 极验通过后，用真实 device_id/secret + 协议生成的 w-C validate 组 encryptData，
   以 form-urlencoded 单次 POST /snb/provider/login；失败立即结束，不重试。
"""
import argparse
import json
import sys
import time
from pathlib import Path
from urllib.parse import urlencode

sys.path.insert(0, ".")
sys.stdout.reconfigure(encoding="utf-8")

from curl_cffi import requests

import wc_try
import xq_session
from xq_crypto import DEFAULT_KEY, sm4_decrypt, sm4_encrypt

BASE_DIR = Path(__file__).resolve().parent
STATE_FILE = BASE_DIR / "xq_browser_state.json"
CAPTURE_FILE = BASE_DIR / "xq_browser_captured_login.json"
LOGIN_URL = "https://www.xueqiu.com/snb/provider/login"


def log(*a):
    print(*a, flush=True)


def main():
    ap = argparse.ArgumentParser(description="真实浏览器状态 + 纯协议单次登录（无浏览器、无重试）")
    ap.add_argument("-phone", required=True)
    ap.add_argument("-password", required=True)
    ap.add_argument("--cookie-out", default="xq_login_cookies.json",
                    help="登录响应 cookie 落盘文件（默认 xq_login_cookies.json）")
    args = ap.parse_args()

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
        except Exception as ex:
            log(f"[!] cookie 注入失败 {c.get('name')}: {ex}")

    # 优先用 --export-only 存进 state 的真实浏览器 XHR headers；没有则回退捕获登录 headers
    captured_headers = state.get("headers") or captured.get("headers") or {}
    header_src = state.get("headers_source") or captured.get("url") or "(fallback)"
    skip_headers = {
        "host", "content-length", "cookie", "content-type",
        "connection", "accept-encoding",
        "sec-fetch-site", "sec-fetch-mode", "sec-fetch-dest", "sec-fetch-user",
        "upgrade-insecure-requests", "priority",
    }
    xq_headers = {}
    for k, v in captured_headers.items():
        if k.startswith(":") or k.lower() in skip_headers:
            continue
        xq_headers[k] = v
    if not any(k.lower() == "origin" for k in xq_headers):
        xq_headers["Origin"] = "https://www.xueqiu.com"
    if xq_headers:
        log(f"[0] 使用真实浏览器 headers（来源 {str(header_src)[:100]}），共 {len(xq_headers)} 项")
    else:
        log("[!] 未找到真实浏览器 headers，回退 xq_session.api_headers()")
        xq_headers = xq_session.api_headers()
    wc_try.XQ_HEADERS = xq_headers

    kv = sess.cookies.get_dict()
    log(f"[0] 注入真实浏览器 cookie 名称: {', '.join(kv.keys())}")
    log(f"[0] 真实指纹 device_id={state['fp_device_id']} ECDH device_id={state['device_id']} "
        f"secret={str(state['secret'])[:8]}***")
    if kv.get("device_id") != state["fp_device_id"]:
        raise RuntimeError("注入后的 cookie device_id 与浏览器指纹不一致，终止")
    if "smidV2" not in kv:
        log("[!] 注意：缺少 smidV2（继续按现有真实状态执行）")

    # 纯协议刷新一次首页，拿到有效匿名 xq token，同时保留真实浏览器 JS cookie
    r = sess.get("https://www.xueqiu.com/", headers=xq_session.home_headers(), timeout=20)
    log(f"[1] 纯协议刷新首页 HTTP {r.status_code}，cookie: {', '.join(sess.cookies.get_dict().keys())}")
    if r.status_code != 200:
        raise RuntimeError(f"刷新首页失败 HTTP {r.status_code}，按约定直接结束")

    # 防止 wc_try 的 sync_cookies 去覆盖 xq_device.json；同步只写内存 state
    def _mem_sync(s, st=None):
        if isinstance(st, dict):
            st["cookies"] = s.cookies.get_dict()
            st["updated_at"] = int(time.time())
        else:
            state["cookies"] = s.cookies.get_dict()
            state["updated_at"] = int(time.time())

    xq_session.sync_cookies = _mem_sync

    # [2] 极验全链路：只调用一次，绝不重试
    log("[2] 跑协议极验单次尝试（w-A/B/拉图/识图/贝塞尔轨迹/w-C）...")
    try:
        res = wc_try.main(phone=args.phone, sess=sess, state=state)
    except Exception as ex:
        log(f"[2] 极验单次异常: {ex!r}，按约定直接结束，不重试")
        return
    if not res:
        log("[2] 极验 w-C 单次未通过（fail/forbidden），按约定直接结束，不重试登录")
        return

    # [3] 极验通过：用真实浏览器 device_id/secret + 协议 validate 组 encryptData
    log("[3] 极验通过，用真实 state + 协议 validate 组装 encryptData ...")
    form = {
        "remember_me": True,
        "xq_geetest": res["xq_geetest"],
        "username": args.phone,
        "password": args.password,
        "captcha": "",
        "geetest_challenge": res["challenge"],
        "geetest_validate": res["validate"],
        "geetest_seccode": res["seccode"],
        "sid": state["fp_device_id"],
        "secret": state["secret"],
        "ee2eDid": state["device_id"],
    }
    plain = json.dumps(form, ensure_ascii=False, separators=(",", ":"))
    enc = sm4_encrypt(plain, DEFAULT_KEY)
    log(f"[3] 明文 {len(plain)} 字符，encryptData {len(enc)} hex")

    body = urlencode({"encryptData": enc})
    post_headers = dict(xq_headers)
    post_headers["Content-Type"] = "application/x-www-form-urlencoded"

    # [4] 单次 POST 登录，无 JSON 兜底、无重试
    log("[4] 协议单次 POST /snb/provider/login (form-urlencoded) ...")
    before_kv = sess.cookies.get_dict().copy()
    try:
        resp = sess.post(LOGIN_URL, data=body.encode("utf-8"), headers=post_headers, timeout=25)
    except Exception as ex:
        log(f"[4] 登录请求异常: {ex!r}，按约定结束，不重试")
        return

    log(f"[4] 登录响应 HTTP {resp.status_code}")
    log(f"[4] 响应体: {resp.text[:500]}")
    j = {}
    try:
        j = resp.json()
    except Exception:
        pass

    # 把响应头 Set-Cookie 和 Session 当前 cookie 立刻落盘（成功/失败都存）
    set_cookie_headers = []
    try:
        if hasattr(resp.headers, "get_list"):
            set_cookie_headers = list(resp.headers.get_list("set-cookie"))
    except Exception:
        set_cookie_headers = []
    if not set_cookie_headers:
        try:
            if hasattr(resp.headers, "multi_items"):
                set_cookie_headers = [v for k, v in resp.headers.multi_items() if k.lower() == "set-cookie"]
        except Exception:
            pass
    after_kv = sess.cookies.get_dict()
    changed_kv = {k: v for k, v in after_kv.items() if before_kv.get(k) != v}
    cookie_out = Path(args.cookie_out)
    if not cookie_out.is_absolute():
        cookie_out = BASE_DIR / cookie_out
    cookie_payload = {
        "saved_at": int(time.time()),
        "login_url": LOGIN_URL,
        "status_code": resp.status_code,
        "error_code": j.get("error_code"),
        "set_cookie_headers": set_cookie_headers,
        "response_cookies": changed_kv,
        "cookies": after_kv,
        "cookie_header": "; ".join(f"{k}={v}" for k, v in after_kv.items()),
    }
    cookie_out.write_text(json.dumps(cookie_payload, ensure_ascii=False, indent=2), encoding="utf-8")
    log(f"[4] Set-Cookie 条数: {len(set_cookie_headers)}，新/变更 cookie: {', '.join(changed_kv.keys()) or '(无)'}")
    log(f"[4] 响应 cookie 已落盘: {cookie_out}")

    if j.get("error_code") == 20091:
        log("[5] [!] 20091 风控二次验证，结束（不重试） redirect_url=" + str(j.get("redirect_url")))
    elif j.get("error_code") is not None:
        log(f"[5] error_code={j.get('error_code')} desc={str(j.get('error_description', ''))[:160]}")
        if j.get("error_code") == 0 and j.get("data"):
            try:
                log("[5] 响应解密: " + sm4_decrypt(j["data"], state["secret"])[:400])
            except Exception as ex:
                log(f"[5] 响应解密失败: {ex}")
    else:
        log(f"[5] 业务响应: {json.dumps(j, ensure_ascii=False)[:400]}")

    kv2 = sess.cookies.get_dict()
    log(f"[5] xq_is_login={kv2.get('xq_is_login', '<missing>')} "
        f"uid_cookie={'set' if kv2.get('u') else 'missing'} "
        f"xq_a_token={'set' if kv2.get('xq_a_token') else 'missing'}")
    if kv2.get("xq_is_login"):
        log("[5] ★ 登录成功")
    log("[*] 结束：极验一轮 + 登录一次，未重试")


if __name__ == "__main__":
    main()
