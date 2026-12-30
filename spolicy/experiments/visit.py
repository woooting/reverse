# -*- coding: utf-8 -*-
"""访问 spolicy.com 目标页：干净 profile、不打开 DevTools，记录网络/控制台/DOM 状态"""
import sys, time, json, urllib.parse, shutil
from pathlib import Path
from playwright.sync_api import sync_playwright

sys.stdout.reconfigure(encoding="utf-8", errors="replace")

BASE = Path(__file__).parent
OUT = BASE / "out"
OUT.mkdir(exist_ok=True)
PROFILE = OUT / "profile_clean"

URL = "https://www.spolicy.com/typePolicy?id=6&name=" + urllib.parse.quote("公示公告")

log_lines = []
def log(kind, msg):
    ts = time.strftime("%H:%M:%S")
    line = f"[{ts}] {kind}: {msg}"
    print(line, flush=True)
    log_lines.append(line)

# 每次测试用全新 profile，避免上次残留状态
if PROFILE.exists():
    shutil.rmtree(PROFILE, ignore_errors=True)
PROFILE.mkdir(parents=True, exist_ok=True)

requests_log = []

with sync_playwright() as p:
    ctx = p.chromium.launch_persistent_context(
        str(PROFILE),
        channel="chrome",
        headless=False,
        locale="zh-CN",
        viewport={"width": 1920, "height": 1080},
        ignore_https_errors=False,
    )
    page = ctx.pages[0] if ctx.pages else ctx.new_page()
    page.set_default_timeout(4000)
    page.set_default_navigation_timeout(60000)

    # ---- 事件监听 ----
    page.on("console", lambda m: log("console", f"[{m.type}] {m.text[:300]}"))
    page.on("pageerror", lambda e: log("pageerror", str(e)[:500]))
    page.on("dialog", lambda d: (log("dialog", f"{d.type}: {d.message[:200]}"), d.dismiss()))
    page.on("crash", lambda: log("crash", "page crashed"))
    page.on("close", lambda: log("close", "page closed"))
    page.on("framenavigated", lambda f: log("navigate", f"main={f == page.main_frame} url={f.url}"))
    page.on("popup", lambda pg: log("popup", pg.url))
    page.on("worker", lambda w: log("worker", w.url))

    def on_request(r):
        try:
            requests_log.append({"t": time.strftime("%H:%M:%S"), "method": r.method,
                                 "url": r.url, "type": r.resource_type})
            log("request", f"{r.method} {r.resource_type} {r.url[:200]}")
        except Exception as e:
            log("request-err", repr(e))
    page.on("request", on_request)

    def on_response(r):
        try:
            log("response", f"{r.status} {r.request.resource_type} {r.url[:200]}")
        except Exception as e:
            log("response-err", repr(e))
    page.on("response", on_response)
    page.on("requestfailed", lambda r: log("requestfailed", f"{r.url[:200]} -> {r.failure}"))

    ctx.on("serviceworker", lambda sw: log("serviceworker", sw.url))
    ctx.on("console", lambda m: None)  # avoid duplicate; page console already logged

    # ---- 导航 ----
    log("action", f"goto {URL}")
    status = None
    try:
        resp = page.goto(URL, wait_until="domcontentloaded", timeout=60000)
        status = resp.status if resp else None
        log("goto", f"status={status} final_url={page.url}")
    except Exception as e:
        log("goto-error", repr(e))

    # ---- 观察 8 秒（让脚本跑起来）----
    log("action", "sleep 8s")
    time.sleep(8)

    # ---- 采集页面状态 ----
    state = {}
    try:
        state["url"] = page.url
        state["title"] = page.title()
        state["readyState"] = page.evaluate("document.readyState")
        state["body_text_len"] = page.evaluate("document.body ? document.body.innerText.length : -1")
        state["body_html_len"] = page.evaluate("document.body ? document.body.innerHTML.length : -1")
        state["body_text_head"] = page.evaluate("document.body ? document.body.innerText.slice(0, 500) : ''")
        state["html_head"] = page.evaluate("document.documentElement.outerHTML.slice(0, 2000)")
        state["scripts"] = page.evaluate("""Array.from(document.scripts).map(s => ({
            src: s.src || null, type: s.type || null, async: s.async, defer: s.defer,
            inline_len: s.src ? 0 : (s.textContent || '').length,
            inline_head: s.src ? null : (s.textContent || '').slice(0, 200)
        }))""")
        state["window_keys_sample"] = page.evaluate("""(() => {
            try { return Object.keys(window).filter(k => /hook|debug|is|zw|vmp/i.test(k)).slice(0,50); } catch(e){ return String(e); }
        })()""")
    except Exception as e:
        log("eval-error", repr(e))
        state["error"] = repr(e)

    log("state", json.dumps(state, ensure_ascii=False, indent=1)[:4000])

    # 截图
    try:
        shot = OUT / "visit1.png"
        page.screenshot(path=str(shot), full_page=False, timeout=10000)
        log("screenshot", str(shot))
    except Exception as e:
        log("screenshot-error", repr(e))

    # 保存 HTML（通过 content() 可能被冻结影响，加 try）
    try:
        html = page.content()
        (OUT / "visit1.html").write_text(html, encoding="utf-8", errors="replace")
        log("html", f"saved len={len(html)}")
    except Exception as e:
        log("html-error", repr(e))

    # cookies / storage 摘要
    try:
        log("cookies", json.dumps([{c["name"]: c["value"][:60] for c in ctx.cookies()}], ensure_ascii=False)[:1000])
    except Exception as e:
        log("cookies-error", repr(e))

    try:
        ctx.close()
    except Exception as e:
        log("close-error", repr(e))

(OUT / "visit1.log").write_text("\n".join(log_lines), encoding="utf-8")
(OUT / "visit1_requests.json").write_text(json.dumps(requests_log, ensure_ascii=False, indent=1), encoding="utf-8")
print("DONE, log saved to", OUT / "visit1.log")
