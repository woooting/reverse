# -*- coding: utf-8 -*-
"""实验 D：CDP enable Debugger 但 setSkipAllPauses(true) -> 若 debugger 不暂停，反调试是否失效"""
import sys, time, json, urllib.parse, shutil
from pathlib import Path
from playwright.sync_api import sync_playwright

sys.stdout.reconfigure(encoding="utf-8", errors="replace")

BASE = Path(__file__).parent
OUT = BASE / "out"
OUT.mkdir(exist_ok=True)
LOG_PATH = OUT / "test_skip.log"
PROFILE = OUT / "profile_skip"
URL = "https://www.spolicy.com/typePolicy?id=6&name=" + urllib.parse.quote("公示公告")

def log(kind, msg):
    line = f"[{time.strftime('%H:%M:%S')}] {kind}: {msg}"
    print(line, flush=True)
    with open(LOG_PATH, "a", encoding="utf-8") as f:
        f.write(line + "\n")
LOG_PATH.write_text("", encoding="utf-8")

if PROFILE.exists():
    shutil.rmtree(PROFILE, ignore_errors=True)
PROFILE.mkdir(parents=True, exist_ok=True)

paused_events = []

with sync_playwright() as p:
    ctx = p.chromium.launch_persistent_context(
        str(PROFILE), channel="chrome", headless=False, locale="zh-CN",
        viewport={"width": 1600, "height": 900},
    )
    page = ctx.pages[0] if ctx.pages else ctx.new_page()
    page.set_default_timeout(3000)
    page.set_default_navigation_timeout(30000)
    page.on("console", lambda m: log("console", f"[{m.type}] {m.text[:160]}"))
    page.on("pageerror", lambda e: log("pageerror", str(e)[:300]))
    page.on("framenavigated", lambda f: log("navigate", f"main={f == page.main_frame} url={f.url[:140]}"))
    page.on("request", lambda r: log("request", f"{r.method} {r.resource_type} {r.url[:130]}"))

    cdp = ctx.new_cdp_session(page)
    cdp.on("Debugger.paused", lambda ev: paused_events.append(ev))
    cdp.send("Debugger.enable")
    cdp.send("Debugger.setSkipAllPauses", {"skip": True})
    log("action", "[D] Debugger.enable + setSkipAllPauses(true), goto commit")

    try:
        resp = page.goto(URL, wait_until="commit", timeout=30000)
        log("goto-commit", f"status={resp.status if resp else None}")
    except Exception as e:
        log("goto-error", repr(e)[:300])

    deadline = time.time() + 12
    while time.time() < deadline:
        try:
            page.wait_for_timeout(300)
        except Exception as e:
            log("wait-err", repr(e)[:150])
            time.sleep(0.3)
        while paused_events:
            ev = paused_events.pop(0)
            frames = ev.get("callFrames", [])
            log("PAUSED", f"reason={ev.get('reason')} frames={len(frames)} top={frames[0].get('functionName') if frames else None}")
            try:
                cdp.send("Debugger.resume")
            except Exception:
                pass

    log("action", f"done waiting; paused total seen after skipAllPauses (should be 0)")

    try:
        cdp.send("Debugger.resume")
    except Exception:
        pass
    try:
        cdp.send("Debugger.disable")
    except Exception:
        pass
    time.sleep(2)

    state = {}
    for k, expr in {
        "url": "location.href", "title": "document.title", "readyState": "document.readyState",
        "body_text_len": "document.body ? document.body.innerText.length : -1",
        "body_text_head": "document.body ? document.body.innerText.slice(0,120) : ''",
        "scripts": "document.scripts.length",
    }.items():
        try:
            state[k] = page.evaluate(expr)
        except Exception as e:
            state[k] = f"<ERR {type(e).__name__}: {str(e)[:100]}>"
    log("state", json.dumps(state, ensure_ascii=False)[:1200])
    try:
        page.screenshot(path=str(OUT / "D.png"), timeout=8000)
        log("screenshot", "D.png")
    except Exception as e:
        log("shot-err", repr(e)[:150])
    try:
        ctx.close()
    except Exception:
        pass

print("DONE")
