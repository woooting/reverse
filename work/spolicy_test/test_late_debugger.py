# -*- coding: utf-8 -*-
"""实验 G：页面加载完成后再 attach Debugger（模拟加载完才打开 DevTools），看是否触发暂停；
   然后刷新（此时 Debugger 已在位）作为对照。"""
import sys, time, json, urllib.parse, shutil
from pathlib import Path
from playwright.sync_api import sync_playwright

sys.stdout.reconfigure(encoding="utf-8", errors="replace")

BASE = Path(__file__).parent
OUT = BASE / "out"
OUT.mkdir(exist_ok=True)
LOG_PATH = OUT / "test_late_debugger.log"
PROFILE = OUT / "profile_late"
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
    page.set_default_timeout(4000)
    page.set_default_navigation_timeout(30000)
    page.on("pageerror", lambda e: log("pageerror", str(e)[:200]))

    # ---- 阶段 1：普通加载（不启用 Debugger）----
    log("action", "[G1] normal load, NO debugger domain")
    try:
        page.goto(URL, wait_until="commit", timeout=30000)
    except Exception as e:
        log("goto-err", repr(e)[:200])
    # 等完全加载
    deadline = time.time() + 10
    while time.time() < deadline:
        try:
            page.wait_for_timeout(250)
            if page.evaluate("document.readyState") == "complete":
                break
        except Exception:
            pass
    time.sleep(2)
    try:
        log("G1-state", json.dumps({
            "title": page.title(), "readyState": page.evaluate("document.readyState"),
            "text_len": page.evaluate("document.body ? document.body.innerText.length : -1"),
        }, ensure_ascii=False))
    except Exception as e:
        log("G1-state-err", repr(e)[:200])

    # ---- 阶段 2：加载完成后，才启用 Debugger 域 ----
    log("action", "[G2] page already loaded; now Debugger.enable (late attach)")
    cdp = ctx.new_cdp_session(page)
    cdp.on("Debugger.paused", lambda ev: paused_events.append(ev))
    cdp.send("Debugger.enable")

    deadline = time.time() + 4
    handled = 0
    while time.time() < deadline:
        try:
            page.wait_for_timeout(250)
        except Exception:
            time.sleep(0.25)
        while paused_events:
            ev = paused_events.pop(0)
            handled += 1
            fr = ev.get("callFrames", [])
            log("G2-PAUSED", f"reason={ev.get('reason')} frames={len(fr)} top={fr[0].get('functionName') if fr else None} "
                             f"col0={fr[0].get('location',{}).get('columnNumber') if fr else None}")
            try:
                cdp.send("Debugger.resume")
            except Exception:
                pass
            if handled >= 3:
                try:
                    cdp.send("Debugger.setSkipAllPauses", {"skip": True})
                except Exception:
                    pass
    log("G2-result", f"late-attach paused count in 4s = {handled}")

    # ---- 阶段 3：对照 —— Debugger 已在位时刷新 ----
    log("action", "[G3] control: reload with Debugger already enabled")
    try:
        cdp.send("Debugger.setSkipAllPauses", {"skip": False})
    except Exception:
        pass
    try:
        page.reload(wait_until="commit", timeout=30000)
        log("G3-reload", "commit ok")
    except Exception as e:
        log("G3-reload-err", repr(e)[:200])

    deadline = time.time() + 5
    handled3 = 0
    while time.time() < deadline:
        try:
            page.wait_for_timeout(250)
        except Exception:
            time.sleep(0.25)
        while paused_events:
            ev = paused_events.pop(0)
            handled3 += 1
            fr = ev.get("callFrames", [])
            log("G3-PAUSED", f"reason={ev.get('reason')} frames={len(fr)} top={fr[0].get('functionName') if fr else None}")
            try:
                cdp.send("Debugger.resume")
            except Exception:
                pass
            if handled3 >= 3:
                try:
                    cdp.send("Debugger.setSkipAllPauses", {"skip": True})
                except Exception:
                    pass
    log("G3-result", f"reload-with-debugger paused count = {handled3}")

    try:
        cdp.send("Debugger.resume")
    except Exception:
        pass
    try:
        cdp.send("Debugger.disable")
    except Exception:
        pass
    try:
        ctx.close()
    except Exception:
        pass

print("DONE")
