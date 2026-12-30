# -*- coding: utf-8 -*-
"""实验 A：--auto-open-devtools-for-tabs 启动（模拟 DevTools 打开），不注入，观察页面行为"""
import sys, time, json, urllib.parse, shutil
from pathlib import Path
from playwright.sync_api import sync_playwright

sys.stdout.reconfigure(encoding="utf-8", errors="replace")

BASE = Path(__file__).parent
OUT = BASE / "out"
OUT.mkdir(exist_ok=True)
PROFILE = OUT / "profile_dt"

URL = "https://www.spolicy.com/typePolicy?id=6&name=" + urllib.parse.quote("公示公告")

log_lines = []
def log(kind, msg):
    line = f"[{time.strftime('%H:%M:%S')}] {kind}: {msg}"
    print(line, flush=True)
    log_lines.append(line)

if PROFILE.exists():
    shutil.rmtree(PROFILE, ignore_errors=True)
PROFILE.mkdir(parents=True, exist_ok=True)

requests_log = []

def attach_logging(page, tag):
    page.on("console", lambda m: log(tag + "-console", f"[{m.type}] {m.text[:300]}"))
    page.on("pageerror", lambda e: log(tag + "-pageerror", str(e)[:500]))
    page.on("dialog", lambda d: (log(tag + "-dialog", f"{d.type}: {d.message[:200]}"), d.dismiss()))
    page.on("crash", lambda: log(tag + "-crash", "page crashed"))
    page.on("close", lambda: log(tag + "-close", "page closed"))
    page.on("framenavigated", lambda f: log(tag + "-navigate", f"main={f == page.main_frame} url={f.url[:200]}"))
    page.on("popup", lambda pg: log(tag + "-popup", pg.url))
    page.on("worker", lambda w: log(tag + "-worker", w.url))

    def on_request(r):
        requests_log.append({"t": time.strftime("%H:%M:%S"), "method": r.method, "url": r.url, "type": r.resource_type})
        log(tag + "-request", f"{r.method} {r.resource_type} {r.url[:200]}")
    page.on("request", on_request)
    page.on("response", lambda r: log(tag + "-response", f"{r.status} {r.request.resource_type} {r.url[:200]}"))
    page.on("requestfailed", lambda r: log(tag + "-requestfailed", f"{r.url[:200]} -> {r.failure}"))

def collect_state(page, tag):
    state = {}
    probes = {
        "url": "location.href",
        "title": "document.title",
        "readyState": "document.readyState",
        "body_text_len": "document.body ? document.body.innerText.length : -1",
        "body_html_len": "document.body ? document.body.innerHTML.length : -1",
        "body_text_head": "document.body ? document.body.innerText.slice(0,300) : ''",
        "scripts_count": "document.scripts.length",
        "body_children": "document.body ? document.body.children.length : -1",
        "navigator_webdriver": "navigator.webdriver",
    }
    for k, expr in probes.items():
        t0 = time.time()
        try:
            state[k] = page.evaluate(expr)
        except Exception as e:
            state[k] = f"<ERR {type(e).__name__}: {str(e)[:120]} after {time.time()-t0:.1f}s>"
    log(tag + "-state", json.dumps(state, ensure_ascii=False, indent=1)[:3000])
    try:
        shot = OUT / f"{tag}.png"
        page.screenshot(path=str(shot), timeout=8000)
        log(tag + "-screenshot", str(shot))
    except Exception as e:
        log(tag + "-screenshot-error", repr(e)[:300])
    try:
        html = page.content()
        (OUT / f"{tag}.html").write_text(html, encoding="utf-8", errors="replace")
        log(tag + "-html", f"saved len={len(html)}")
    except Exception as e:
        log(tag + "-html-error", repr(e)[:300])

with sync_playwright() as p:
    ctx = p.chromium.launch_persistent_context(
        str(PROFILE),
        channel="chrome",
        headless=False,
        locale="zh-CN",
        viewport={"width": 1600, "height": 900},
        args=["--auto-open-devtools-for-tabs"],
    )
    page = ctx.pages[0] if ctx.pages else ctx.new_page()
    page.set_default_timeout(4000)
    page.set_default_navigation_timeout(45000)
    attach_logging(page, "A1")

    log("action", f"[A1] goto {URL}  (DevTools auto-open)")
    try:
        resp = page.goto(URL, wait_until="domcontentloaded", timeout=45000)
        log("A1-goto", f"status={resp.status if resp else None} url={page.url}")
    except Exception as e:
        log("A1-goto-error", repr(e)[:400])

    time.sleep(8)
    collect_state(page, "A1")

    # 模拟：DevTools 打开状态下刷新
    log("action", "[A2] reload (DevTools still open)")
    try:
        resp = page.reload(wait_until="domcontentloaded", timeout=45000)
        log("A2-reload", f"status={resp.status if resp else None} url={page.url}")
    except Exception as e:
        log("A2-reload-error", repr(e)[:400])

    time.sleep(8)
    collect_state(page, "A2")

    try:
        ctx.close()
    except Exception as e:
        log("close-error", repr(e)[:300])

(OUT / "visit_devtools.log").write_text("\n".join(log_lines), encoding="utf-8")
(OUT / "visit_devtools_requests.json").write_text(json.dumps(requests_log, ensure_ascii=False, indent=1), encoding="utf-8")
print("DONE")
