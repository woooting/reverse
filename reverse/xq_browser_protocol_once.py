# -*- coding: utf-8 -*-
"""真实有头浏览器导出会话状态 → 协议单次提交登录（严格一次，无重试）。

流程：
1. 用有头 Chrome 打开一个 profile 副本（不碰原 profile），清掉登录态 cookie，
   重新访问雪球首页，让真实浏览器 JS 生成/保留真实指纹 device_id、s/bid 等 cookie，
   并读取 localStorage 的 DEVICE_INFO（浏览器 ECDH device_id + secret）。
2. 走真实登录 UI + 脚本滑块（贝塞尔轨迹），让浏览器完成极验；在浏览器即将提交
   /snb/provider/login 时拦截并 abort（请求不会到达服务端），拿到浏览器真实的
   xq_geetest / challenge / validate / seccode / sid 等字段。
3. 用抓到的浏览器状态（全量 cookie + DEVICE_INFO secret/device_id）走 curl_cffi
   协议栈，只提交一次 /snb/provider/login。失败立即结束，绝不重试。

用法：
  python xq_browser_protocol_once.py -phone 138xxxx -password 'xxx' --export-only
  python xq_browser_protocol_once.py -phone 138xxxx -password 'xxx'
"""
import argparse
import json
import re
import shutil
import sys
import time
from pathlib import Path
from urllib.parse import parse_qsl, urlencode

sys.path.insert(0, ".")
sys.stdout.reconfigure(encoding="utf-8")

from curl_cffi import requests
from playwright.sync_api import sync_playwright

import xq_browser_login as bl
from xq_crypto import DEFAULT_KEY, sm4_decrypt, sm4_encrypt

BASE_DIR = Path(__file__).resolve().parent
PROFILE_SRC = BASE_DIR / ".xq_browser_profile"
STATE_FILE = BASE_DIR / "xq_browser_state.json"

AUTH_COOKIE_NAMES = {
    "xq_a_token", "xqat", "xq_r_token", "xq_id_token",
    "xq_is_login", "remember", "u", "cookiesu",
    "GeeTestUser", "GeeTestAjaxUser",
}
LOGIN_URL = "https://www.xueqiu.com/snb/provider/login"


def log(*a):
    print(*a, flush=True)


def copy_profile(dst: Path):
    if dst.exists():
        shutil.rmtree(dst)
    shutil.copytree(PROFILE_SRC, dst, ignore=shutil.ignore_patterns("LOCK", "Singleton*"))
    log(f"[*] profile 已复制: {PROFILE_SRC.name} -> {dst}")


def clear_login_cookies(ctx):
    """保留 device_id / smidV2 / Hm_* 等，只清登录态及匿名会话 cookie，模拟登出状态。"""
    all_cookies = ctx.cookies()
    keep = []
    dropped = []
    for c in all_cookies:
        dom = c.get("domain") or ""
        if "xueqiu.com" in dom and c.get("name") in AUTH_COOKIE_NAMES:
            dropped.append(f"{dom}:{c.get('name')}")
            continue
        keep.append(c)
    ctx.clear_cookies()
    to_add = []
    for c in keep:
        item = {
            "name": c["name"],
            "value": c["value"],
            "domain": c["domain"],
            "path": c.get("path", "/"),
            "secure": bool(c.get("secure", False)),
            "httpOnly": bool(c.get("httpOnly", False)),
        }
        if c.get("expires") and c["expires"] > 0:
            item["expires"] = c["expires"]
        if c.get("sameSite"):
            item["sameSite"] = c["sameSite"]
        to_add.append(item)
    if to_add:
        ctx.add_cookies(to_add)
    log(f"[*] 清理登录态 cookie: {', '.join(dropped) if dropped else '(无)'}")
    return keep


def read_local_storage(page):
    return page.evaluate(
        """() => {
            const out = {};
            for (let i = 0; i < localStorage.length; i++) {
                const k = localStorage.key(i);
                out[k] = localStorage.getItem(k);
            }
            return { keys: Object.keys(out), DEVICE_INFO: out['DEVICE_INFO'] || null,
                     expires_time: out['expires_time'] || null };
        }"""
    )


def decrypt_device_info(raw):
    if not raw:
        return None
    return json.loads(sm4_decrypt(raw, DEFAULT_KEY))


def export_state(ctx, page, out_file: Path, browser_headers=None, headers_source=""):
    cookies = ctx.cookies(["https://www.xueqiu.com", "https://xueqiu.com"])
    kv = {c["name"]: c["value"] for c in cookies}
    ls = read_local_storage(page)
    dev = decrypt_device_info(ls.get("DEVICE_INFO"))
    browser_headers = {k: v for k, v in (browser_headers or {}).items() if not k.startswith(":")}
    state = {
        "exported_at": int(time.time()),
        "page_url": page.url,
        "cookies": cookies,
        "cookie_kv": kv,
        "fp_device_id": kv.get("device_id", ""),
        "device_id": (dev or {}).get("device_id", ""),
        "secret": (dev or {}).get("secret", ""),
        "local_storage": ls,
        "headers": browser_headers,
        "headers_source": headers_source,
    }
    out_file.write_text(json.dumps(state, ensure_ascii=False, indent=2), encoding="utf-8")
    log(f"[*] 页面 URL: {page.url}")
    log(f"[*] localStorage keys: {ls.get('keys')}")
    if dev:
        log(f"[*] DEVICE_INFO 解密: device_id={dev.get('device_id')} secret={str(dev.get('secret', ''))[:8]}***")
    else:
        log("[*] DEVICE_INFO 解密: (空/失败)")
    log(f"[*] cookie 名称: {', '.join(kv.keys())}")
    log(f"[*] device_id(cookie/fp): {kv.get('device_id', '(missing)')}")
    if browser_headers:
        log(f"[*] 浏览器 XHR headers 已保存: {len(browser_headers)} 项，来源 {headers_source[:120]}")
    else:
        log("[!] 未捕获到浏览器 XHR headers（state.headers 为空）")
    log(f"[*] state 已写入: {out_file}")
    return state, dev, kv


def open_context(p, user_data: Path):
    ctx = p.chromium.launch_persistent_context(
        user_data_dir=str(user_data),
        channel="chrome",
        headless=False,
        viewport=None,
        locale="zh-CN",
        timezone_id="Asia/Shanghai",
        args=["--disable-blink-features=AutomationControlled", "--start-maximized"],
    )
    ctx.add_init_script("Object.defineProperty(navigator,'webdriver',{get:()=>undefined});")
    page = ctx.pages[0] if ctx.pages else ctx.new_page()
    return ctx, page


def protocol_submit_once(state, captured_login, password):
    """用浏览器状态/抓到的极验 validate，仅通过 curl_cffi 提交一次登录。绝不重试。"""
    post_data = captured_login.get("post_data") or ""
    headers = captured_login.get("headers") or {}
    body_form = parse_qsl(post_data, keep_blank_values=True)
    body_dict = dict(body_form)
    if "encryptData" in body_dict:
        body_mode = "form"
        enc_browser = body_dict["encryptData"]
    else:
        body_json = json.loads(post_data)
        body_mode = "json"
        enc_browser = body_json["encryptData"]
    log(f"[*] 浏览器请求体格式: {body_mode}，字段: {list(body_dict.keys())}")

    # 浏览器 encryptData 用 defaultKey(SM4) 加密，响应才用协商 secret 加密
    plain_browser = sm4_decrypt(enc_browser, DEFAULT_KEY)
    obj_browser = json.loads(plain_browser)
    dev = {"device_id": state.get("device_id"), "secret": state.get("secret")}
    kv = state.get("cookie_kv") or {}
    log(f"[*] 浏览器 encryptData 已解密，字段: {list(obj_browser.keys())}")
    log(f"[*] 浏览器明文校验: sid={obj_browser.get('sid')} ee2eDid={obj_browser.get('ee2eDid')} "
        f"secret_match={obj_browser.get('secret') == dev['secret']}")
    log(f"[*] 浏览器 cookie device_id 一致: {obj_browser.get('sid') == kv.get('device_id')}")
    safe_headers = {k: ("***" if k.lower() == "cookie" else v) for k, v in headers.items()}
    log(f"[*] 浏览器 headers: {json.dumps(safe_headers, ensure_ascii=False)}")

    # 用协议侧重建明文并加密，验证与浏览器逐字节一致
    rebuilt = {}
    for k in obj_browser.keys():
        rebuilt[k] = obj_browser[k]
    if password:
        rebuilt["password"] = password
    plain_proto = json.dumps(rebuilt, ensure_ascii=False, separators=(",", ":"))
    enc_proto = sm4_encrypt(plain_proto, DEFAULT_KEY)
    log(f"[*] 协议 encryptData 与浏览器一致: {enc_proto == enc_browser}")

    sess = requests.Session(impersonate="chrome152")
    proto_headers = {}
    for k, v in headers.items():
        lk = k.lower()
        if lk in ("host", "content-length", "cookie", "content-type"):
            continue
        proto_headers[k] = v
    raw_cookie = headers.get("cookie") or headers.get("Cookie")
    if raw_cookie:
        proto_headers["Cookie"] = raw_cookie
    else:
        # 兜底：从 state.cookies 拼 Cookie
        proto_headers["Cookie"] = "; ".join(f"{c['name']}={c['value']}" for c in state.get("cookies", []))
    ct = headers.get("content-type") or headers.get("Content-Type") or (
        "application/x-www-form-urlencoded" if body_mode == "form" else "application/json"
    )
    proto_headers["Content-Type"] = ct

    if body_mode == "form":
        fields = [(k, (enc_proto if k == "encryptData" else v)) for k, v in body_form]
        body_proto = urlencode(fields)
    else:
        body_proto = json.dumps({"encryptData": enc_proto}, separators=(",", ":"))

    log(f"[*] 协议单次 POST /snb/provider/login ... (body_mode={body_mode})")
    resp = sess.post(
        LOGIN_URL,
        data=body_proto.encode("utf-8"),
        headers=proto_headers,
        timeout=25,
    )

    log(f"[*] 登录响应 HTTP {resp.status_code}")
    log(f"[*] 响应体: {resp.text[:500]}")
    j = {}
    try:
        j = resp.json()
    except Exception:
        pass
    if j.get("error_code") == 20091:
        log("[!] 20091 风控二次验证，结束（不重试）")
        log("    redirect_url: " + str(j.get("redirect_url")))
    elif j.get("error_code") is not None:
        log(f"[!] error_code={j.get('error_code')} desc={str(j.get('error_description', ''))[:160]}")
    elif j.get("data"):
        try:
            dec = sm4_decrypt(j["data"], dev["secret"])
            log(f"[+] 响应解密成功: {dec[:400]}")
        except Exception as ex:
            log(f"[!] 响应 data 解密失败: {ex}")
    else:
        log(f"[*] 业务响应: {json.dumps(j, ensure_ascii=False)[:400]}")

    # 打印 Set-Cookie / 当前 cookie
    try:
        sc = resp.headers.get_list("set-cookie")
    except Exception:
        sc = []
    log(f"[*] 响应 Set-Cookie 条数: {len(sc)}")
    for x in sc:
        log("    " + x[:160])
    kv2 = sess.cookies.get_dict()
    log("[*] 协议会话收到的 cookie: " + "; ".join(f"{k}={v}" for k, v in kv2.items()))
    log(f"[*] xq_is_login = {kv2.get('xq_is_login', '<missing>')}")
    log("[*] 结束：本次只提交了一次登录请求，未重试")


def main():
    ap = argparse.ArgumentParser(description="真实浏览器状态 → 协议单次登录（无重试）")
    ap.add_argument("-phone", default="", help="手机号（--export-only 时可不填）")
    ap.add_argument("-password", default="", help="密码（--export-only 时可不填）")
    ap.add_argument("--profile-dir", default=".xq_browser_profile_run", help="profile 副本目录")
    ap.add_argument("--export-only", action="store_true", help="只导出浏览器状态，不触发登录/极验")
    ap.add_argument("--from-captured", action="store_true",
                    help="不启动浏览器：复用已落盘的浏览器请求+状态，只发一次协议登录")
    ap.add_argument("--skip-copy", action="store_true", help="复用已存在的 profile 副本（不重新覆盖）")
    args = ap.parse_args()

    if args.from_captured:
        state = json.loads(STATE_FILE.read_text(encoding="utf-8"))
        captured_login = json.loads(
            (BASE_DIR / "xq_browser_captured_login.json").read_text(encoding="utf-8")
        )
        log("[*] --from-captured：不启动浏览器，直接用已捕获状态发一次协议登录")
        protocol_submit_once(state, captured_login, args.password)
        return

    work_profile = Path(args.profile_dir)
    if not args.skip_copy:
        copy_profile(work_profile)
    else:
        log(f"[*] 复用 profile 副本: {work_profile}")

    captured = {}
    captured_browser_headers = {}
    login_resps = []
    slide_resps = []

    with sync_playwright() as p:
        ctx, page = open_context(p, work_profile)

        clear_login_cookies(ctx)

        def on_browser_request(req):
            try:
                if req.resource_type not in ("xhr", "fetch"):
                    return
                url = req.url or ""
                if "xueqiu.com" not in url:
                    return
                h = req.all_headers()
                if "user-agent" not in {k.lower() for k in h}:
                    return
                # 优先级：/snb/provider/* (2) > www.xueqiu.com XHR (1) > 其他子域 (0)
                score = 2 if "/snb/provider/" in url else (1 if "://www.xueqiu.com/" in url else 0)
                cur_score = int(captured_browser_headers.get("score", -1))
                if captured_browser_headers and score <= cur_score:
                    return
                captured_browser_headers.clear()
                captured_browser_headers.update({
                    "url": url,
                    "method": req.method,
                    "resource_type": req.resource_type,
                    "headers": h,
                    "score": score,
                })
                log(f"[*] 捕获浏览器请求 headers(score={score}): {req.method} {url[:120]}")
            except Exception:
                pass

        page.on("request", on_browser_request)

        # 访问首页：让真实浏览器发送 JS 指纹/风控 cookie，并读取 localStorage
        page.goto("https://xueqiu.com/", wait_until="domcontentloaded", timeout=60000)
        page.wait_for_timeout(5000)
        log(f"[*] 首页加载完成: {page.url}")

        def _export():
            return export_state(
                ctx, page, STATE_FILE,
                browser_headers=captured_browser_headers.get("headers") or {},
                headers_source=captured_browser_headers.get("url", ""),
            )

        state, dev, kv = _export()
        if not dev or not dev.get("device_id") or not dev.get("secret"):
            raise RuntimeError("DEVICE_INFO 缺失或解密失败，终止")
        if not kv.get("device_id"):
            raise RuntimeError("cookie device_id 缺失，终止")

        if args.export_only:
            log("[*] --export-only：未触发登录/极验，结束")
            ctx.close()
            return

        if not args.phone or not args.password:
            raise RuntimeError("完整流程需要 -phone 和 -password")

        def on_login_route(route):
            req = route.request
            if "login" not in captured:
                captured["login"] = {
                    "url": req.url,
                    "method": req.method,
                    "headers": req.all_headers(),
                    "post_data": req.post_data,
                }
                # 立刻落盘，避免后续解析异常丢失这次浏览器真实请求
                (BASE_DIR / "xq_browser_captured_login.json").write_text(
                    json.dumps(captured["login"], ensure_ascii=False, indent=2),
                    encoding="utf-8",
                )
                log("[*] 已拦截浏览器 /snb/provider/login 请求并 abort（不会发到服务端）")
            route.abort()

        page.route("**/snb/provider/login", on_login_route)

        def on_response(resp):
            try:
                if "/get.php" in resp.url and ("is_next=true" in resp.url or "slide3" in resp.url):
                    slide_resps.append(resp)
            except Exception:
                pass

        page.on("response", on_response)

        # --- 打开登录弹窗 ---
        if page.locator("input[name=username]:visible").count() == 0:
            clicked = False
            cand = page.get_by_text("登录", exact=True)
            for i in range(cand.count()):
                el = cand.nth(i)
                try:
                    if el.is_visible():
                        el.click(timeout=3000)
                        clicked = True
                        break
                except Exception:
                    pass
            log(f"[*] 点击登录入口: {clicked}")
            page.wait_for_timeout(1500)

        tab = page.get_by_text("账号密码登录", exact=True)
        tab.wait_for(state="visible", timeout=20000)
        tab.click()
        page.wait_for_timeout(300)

        u = page.locator("input[name=username]:visible").first
        u.wait_for(state="visible", timeout=10000)
        u.click()
        u.fill("")
        u.press_sequentially(args.phone, delay=50)
        page.wait_for_timeout(250)

        pw = page.locator("input[name=password]:visible").first
        pw.wait_for(state="visible", timeout=10000)
        pw.click()
        pw.fill("")
        pw.press_sequentially(args.password, delay=60)
        page.wait_for_timeout(350)

        log(f"[*] 协议勾选: {bl.click_agree(page)}")

        btn = page.locator("div[class*='modal__login__btn']").filter(has_text="登").first
        btn.wait_for(state="visible", timeout=5000)
        btn.click()

        fr = bl.find_slider_frame(page, timeout=12)
        if fr is None:
            txt = ""
            try:
                txt = page.locator("body").inner_text(timeout=2000)[:300]
            except Exception:
                pass
            if "请阅读并勾选协议" in txt:
                log("[!] 提示未勾选协议，补勾一次")
                bl.click_agree(page)
                page.wait_for_timeout(200)
                btn.click()
                fr = bl.find_slider_frame(page, timeout=12)
        if fr is None:
            page.screenshot(path="xq_browser_fail.png", full_page=True)
            raise RuntimeError("未等到极验滑块（截图 xq_browser_fail.png），按约定直接结束")

        page.wait_for_timeout(800)
        res = bl.read_gap_from_canvas(page, timeout=6)
        if res is None:
            res = bl.read_gap_from_network(page, ctx, fr, slide_resps, timeout=8)
        if res is None:
            page.screenshot(path="xq_browser_fail.png", full_page=True)
            raise RuntimeError("缺口识别失败（截图 xq_browser_fail.png），直接结束")
        gap_x, scale, cw = res
        log(f"[*] 极验 iframe 已出现；图宽={cw} 缺口x={gap_x} scale={scale:.3f}")
        bl.human_drag(page, fr, gap_x, scale)

        deadline = time.time() + 25
        while time.time() < deadline and "login" not in captured:
            page.wait_for_timeout(200)
        if "login" not in captured:
            page.screenshot(path="xq_browser_fail.png", full_page=True)
            raise RuntimeError("滑块后 25s 未拦截到登录请求（截图 xq_browser_fail.png），直接结束")

        # 重新导出滑块之后的最新 cookie（含 GeeTestUser 等）与 DEVICE_INFO
        state, dev, kv = _export()
        captured_login = captured["login"]
        login_resps.append(captured_login)

        # 关闭浏览器（避免页面继续操作），然后协议侧单次提交
        ctx.close()
        protocol_submit_once(state, captured_login, args.password)


if __name__ == "__main__":
    main()
