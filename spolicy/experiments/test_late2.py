# -*- coding: utf-8 -*-
"""实验 G2：加载完成后 attach Debugger，抓首次暂停的完整调用栈（看是谁在周期性触发）"""
import sys, time, json, urllib.parse, shutil
from pathlib import Path
from playwright.sync_api import sync_playwright

sys.stdout.reconfigure(encoding="utf-8", errors="replace")

BASE = Path(__file__).parent
OUT = BASE / "out"
OUT.mkdir(exist_ok=True)
LOG_PATH = OUT / "test_late2.log"
PROFILE = OUT / "profile_late2"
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
scripts_map = {}

with sync_playwright() as p:
    ctx = p.chromium.launch_persistent_context(
        str(PROFILE), channel="chrome", headless=False, locale="zh-CN",
        viewport={"width": 1600, "height": 900},
    )
    page = ctx.pages[0] if ctx.pages else ctx.new_page()
    page.set_default_timeout(4000)
    page.set_default_navigation_timeout(30000)

    page.goto(URL, wait_until="commit", timeout=30000)
    deadline = time.time() + 10
    while time.time() < deadline:
        try:
            page.wait_for_timeout(250)
            if page.evaluate("document.readyState") == "complete":
                break
        except Exception:
            pass
    time.sleep(3)
    log("action", "loaded; now Debugger.enable (late attach)")
    t_attach = time.time()

    cdp = ctx.new_cdp_session(page)
    cdp.on("Debugger.scriptParsed", lambda ev: scripts_map.__setitem__(ev.get("scriptId"), ev.get("url") or ""))
    cdp.on("Debugger.paused", lambda ev: paused_events.append((time.time() - t_attach, ev)))
    cdp.send("Debugger.enable")

    deadline = time.time() + 5
    handled = 0
    while time.time() < deadline:
        try:
            page.wait_for_timeout(200)
        except Exception:
            time.sleep(0.2)
        while paused_events:
            dt, ev = paused_events.pop(0)
            handled += 1
            fr = ev.get("callFrames", [])
            log("PAUSED", f"#{handled} +{dt:.2f}s reason={ev.get('reason')} frames={len(fr)}")
            for i, f in enumerate(fr):
                loc = f.get("location", {})
                url = scripts_map.get(loc.get("scriptId"), "")
                log("frame", f"  #{i} fn={f.get('functionName')!r} url={url[-40:]} sid={loc.get('scriptId')} col={loc.get('columnNumber')}")
            if handled == 1:
                # 抓第一帧 this 验证
                pass
            try:
                cdp.send("Debugger.resume")
            except Exception:
                pass
            if handled >= 2:
                try:
                    cdp.send("Debugger.setSkipAllPauses", {"skip": True})
                except Exception:
                    pass
    log("result", f"paused={handled}")
    try:
        cdp.send("Debugger.disable")
    except Exception:
        pass
    try:
        ctx.close()
    except Exception:
        pass

print("DONE")
