# -*- coding: utf-8 -*-
"""雪球协议统一会话 / 设备状态管理。

所有协议脚本（xq_negotiate / wc_try / xq_login）共用这里的 Session 和 xq_device.json：
- 不再硬编码旧 XQ_COOKIE：首次访问首页，由服务器 Set-Cookie 下发
  cookiesu / u / xq_a_token / xqat / xq_r_token / xq_id_token 等；
- fp_device_id：浏览器指纹 cookie `device_id`（32 hex，登录明文 sid 用），生成一次后持久化；
- device_id + secret：/snb/provider/public_key ECDH 协商结果（48h 有效），
  device_id 用于登录明文 ee2eDid，secret 用于 SM4 响应解密；
- cookies 快照：当前 Session 的 cookie，下次运行恢复进同一个 Session，保持一致。

xq_device.json 字段：
  device_id      ECDH client_id（ee2eDid 用）
  secret         协商密钥
  fp_device_id   指纹 cookie device_id（sid 用）
  cookies        会话 cookie 快照
  negotiated_at  协商时间戳（秒）
  updated_at     最近同步时间戳
"""
import json
import secrets
import sys
import time
from pathlib import Path

from curl_cffi import requests

sys.path.insert(0, ".")
sys.stdout.reconfigure(encoding="utf-8")
from xq_crypto import negotiate_secret, sm2_keypair

BASE = "https://www.xueqiu.com"
STATE_FILE = Path(__file__).resolve().with_name("xq_device.json")
STATE_TTL = 48 * 3600  # 48h

UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/159.0.0.0 Safari/537.36")


def home_headers():
    return {
        "User-Agent": UA,
        "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,image/webp,*/*;q=0.8",
        "Accept-Language": "zh-CN,zh;q=0.9",
        "Sec-Fetch-Site": "none",
        "Sec-Fetch-Mode": "navigate",
        "Sec-Fetch-Dest": "document",
        "Sec-Fetch-User": "?1",
        "Upgrade-Insecure-Requests": "1",
    }


def api_headers(extra=None):
    h = {
        "User-Agent": UA,
        "Accept": "application/json, text/plain, */*",
        "Accept-Language": "zh-CN,zh;q=0.9",
        "Origin": "https://www.xueqiu.com",
        "Referer": "https://www.xueqiu.com/",
        "sec-ch-ua": '"Google Chrome";v="159", "Chromium";v="159", "Not;A=Brand";v="24"',
        "sec-ch-ua-mobile": "?0",
        "sec-ch-ua-platform": '"Windows"',
        "Sec-Fetch-Site": "same-origin",
        "Sec-Fetch-Mode": "cors",
        "Sec-Fetch-Dest": "empty",
    }
    if extra:
        h.update(extra)
    return h


def geetest_headers():
    return {
        "User-Agent": UA,
        "Accept": "*/*",
        "Referer": "https://www.xueqiu.com/",
        "Sec-Fetch-Site": "cross-site",
        "Sec-Fetch-Mode": "no-cors",
        "Sec-Fetch-Dest": "script",
        "Accept-Language": "zh-CN,zh;q=0.9",
    }


def load_state():
    if STATE_FILE.exists():
        try:
            return json.loads(STATE_FILE.read_text(encoding="utf-8"))
        except Exception:
            pass
    return {}


def save_state(state):
    STATE_FILE.write_text(json.dumps(state, ensure_ascii=False, indent=2), encoding="utf-8")


def sync_cookies(sess, state):
    """把当前 Session 的 cookie 同步进 state 并落盘。"""
    state["cookies"] = sess.cookies.get_dict()
    state["updated_at"] = int(time.time())
    save_state(state)


def refresh_home(sess, state):
    """访问雪球首页，让服务器 Set-Cookie 下发/刷新当前会话 cookie（不再用硬编码旧 cookie）。"""
    r = sess.get(f"{BASE}/", headers=home_headers(), timeout=20)
    cookies = sess.cookies.get_dict()
    print(f"[xq_session] 首页 HTTP {r.status_code}，当前 cookie: {', '.join(cookies.keys())}")
    sync_cookies(sess, state)
    return r


def new_session(state=None):
    """创建 curl_cffi Session：恢复 state 里的 cookie + 指纹 cookie device_id。
    如果 state 里没有会话 cookie（首次运行），先访问首页 bootstrap。
    """
    if state is None:
        state = load_state()
    sess = requests.Session(impersonate="chrome152")

    # 恢复上次保存的 cookie
    for k, v in (state.get("cookies") or {}).items():
        try:
            sess.cookies.set(k, v, domain=".xueqiu.com", path="/")
        except Exception:
            pass

    # 稳定的指纹 cookie device_id（对应浏览器 main.js 的 x64hash128 指纹结果）
    if not state.get("fp_device_id"):
        state["fp_device_id"] = secrets.token_hex(16)
    try:
        sess.cookies.set("device_id", state["fp_device_id"], domain=".xueqiu.com", path="/")
    except Exception:
        pass

    saved = state.get("cookies") or {}
    if not saved.get("xq_a_token") or not saved.get("cookiesu"):
        refresh_home(sess, state)
    return sess


def ensure_negotiated(sess, state, force=False):
    """确保 state 里有有效的 device_id(ECDH client_id) + secret；超过 48h 自动重新协商。"""
    now = int(time.time())
    ts = int(state.get("negotiated_at") or 0)
    if (not force and state.get("device_id") and state.get("secret")
            and now - ts < STATE_TTL):
        return state

    pub, priv = sm2_keypair()
    r = sess.get(
        f"{BASE}/snb/provider/public_key",
        params={"publicKey": pub, "ee2e_did": state.get("device_id") or ""},
        headers=api_headers(),
        timeout=20,
    )
    print(f"[xq_session] public_key HTTP {r.status_code}")
    j = r.json()
    data = j.get("data") or j
    client_id, server_pub = data["client_id"], data["public_key"]
    secret = negotiate_secret(priv, server_pub)
    state["device_id"] = client_id
    state["secret"] = secret
    state["negotiated_at"] = now
    sync_cookies(sess, state)
    print(f"[xq_session] ECDH 协商成功 device_id={client_id} secret={secret}")
    return state


def prepare_session(fresh_home=True, force_negotiate=False):
    """统一入口：返回 (sess, state)。xq_negotiate / wc_try / xq_login 都用它。"""
    state = load_state()
    had_cookies = bool(state.get("cookies"))
    sess = new_session(state)  # 无 cookie 时内部已 bootstrap 首页
    if fresh_home and had_cookies:
        refresh_home(sess, state)
    ensure_negotiated(sess, state, force=force_negotiate)
    return sess, state


if __name__ == "__main__":
    sess, st = prepare_session()
    print("\n=== state ===")
    print({k: (v if k not in ("secret", "cookies") else "***") for k, v in st.items()})
    print("cookies:", list((st.get("cookies") or {}).keys()))
