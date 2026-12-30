# -*- coding: utf-8 -*-
"""实验 B：不打开 DevTools UI，仅 CDP Debugger.enable，观察是否触发 debugger 暂停；抓 VM 源码与 this"""
import sys, time, json, urllib.parse, shutil
from pathlib import Path
from playwright.sync_api import sync_playwright

sys.stdout.reconfigure(encoding="utf-8", errors="replace")

BASE = Path(__file__).parent
OUT = BASE / "out"
OUT.mkdir(exist_ok=True)
LOG_PATH = OUT / "visit_nodevtools_dbg.log"
PROFILE = OUT / "profile_b"

URL = "https://www.spolicy.com/typePolicy?id=6&name=" + urllib.parse.quote("公示公告")

def log(kind, msg):
    line = f"[{time.strftime('%H:%M:%S')}] {kind}: {msg}"
    print(line, flush=True)
    try:
        with open(LOG_PATH, "a", encoding="utf-8") as f:
            f.write(line + "\n")
    except Exception:
        pass

LOG_PATH.write_text("", encoding="utf-8")

if PROFILE.exists():
    shutil.rmtree(PROFILE, ignore_errors=True)
PROFILE.mkdir(parents=True, exist_ok=True)

scripts_map = {}
paused_events = []
requests_log = []

def cdp_eval(cdp, frame_id, expr):
    try:
        r = cdp.send("Debugger.evaluateOnCallFrame", {
            "callFrameId": frame_id, "expression": expr, "returnByValue": True, "silent": True,
        })
        res = r.get("result", {})
        return res.get("value", res.get("description", res.get("type", str(r.get("exceptionDetails", ""))[:200])))
    except Exception as e:
        return f"<EVAL-ERR {type(e).__name__}: {str(e)[:120]}>"

def inspect_and_resume(cdp, ev, idx):
    frames = ev.get("callFrames", [])
    log("PAUSED", f"#{idx} reason={ev.get('reason')} frames={len(frames)}")
    for i, f in enumerate(frames[:6]):
        loc = f.get("location", {})
        info = scripts_map.get(loc.get("scriptId"), {})
        log("PAUSED-frame", f"#{i} fn={f.get('functionName')!r} url={info.get('url','?')} sid={loc.get('scriptId')} "
                            f"len={info.get('length')} line={loc.get('lineNumber')} col={loc.get('columnNumber')}")
    if idx == 1:
        # 抓 VM 脚本源码
        try:
            sid = frames[0].get("location", {}).get("scriptId")
            src = cdp.send("Debugger.getScriptSource", {"scriptId": sid})
            log("VM-SOURCE", f"sid={sid}: {json.dumps(src.get('scriptSource', ''))[:500]}")
        except Exception as e:
            log("VM-SOURCE-err", repr(e)[:200])
    for i, f in enumerate(frames[:2]):
        fid = f.get("callFrameId")
        for expr in ["String(this)", "this && this.length", "typeof script !== 'undefined' ? String(script).slice(0,120) : 'NO script'"]:
            log("PAUSED-eval", f"frame{i} [{expr[:50]}] => {str(cdp_eval(cdp, fid, expr))[:200]}")
    try:
        cdp.send("Debugger.resume")
    except Exception as e:
        log("resume-err", repr(e)[:150])

with sync_playwright() as p:
    ctx = p.chromium.launch_persistent_context(
        str(PROFILE), channel="chrome", headless=False, locale="zh-CN",
        viewport={"width": 1600, "height": 900},
        # 注意：没有 --auto-open-devtools-for-tabs
    )
    page = ctx.pages[0] if ctx.pages else ctx.new_page()
    page.set_default_timeout(3000)
    page.set_default_navigation_timeout(30000)

    page.on("console", lambda m: log("console", f"[{m.type}] {m.text[:200]}"))
    page.on("pageerror", lambda e: log("pageerror", str(e)[:300]))
    page.on("request", lambda r: (requests_log.append(r.url), log("request", f"{r.method} {r.resource_type} {r.url[:160]}")))
    page.on("response", lambda r: log("response", f"{r.status} {r.request.resource_type} {r.url[:160]}"))
    page.on("framenavigated", lambda f: log("navigate", f"main={f == page.main_frame} url={f.url[:160]}"))

    cdp = ctx.new_cdp_session(page)
    def on_script_parsed(ev):
        scripts_map[ev.get("scriptId")] = {
            "url": ev.get("url") or "", "length": ev.get("length"), "hash": ev.get("hash", "")[:16],
        }
    cdp.on("Debugger.scriptParsed", on_script_parsed)
    cdp.on("Debugger.paused", lambda ev: paused_events.append(ev))
    cdp.send("Debugger.enable")
    log("action", "[B] Debugger.enable done (NO DevTools UI); goto commit")

    try:
        resp = page.goto(URL, wait_until="commit", timeout=30000)
        log("goto-commit", f"status={resp.status if resp else None}")
    except Exception as e:
        log("goto-error", repr(e)[:300])

    handled = 0
    deadline = time.time() + 15
    while time.time() < deadline:
        try:
            page.wait_for_timeout(300)
        except Exception as e:
            log("wait-err", repr(e)[:150])
            time.sleep(0.3)
        while handled < len(paused_events):
            ev = paused_events[handled]
            handled += 1
            inspect_and_resume(cdp, ev, handled)
        if handled >= 8:
            break

    log("action", f"paused total={len(paused_events)} handled={handled}")

    # 停止调试器并恢复页面，才能 evaluate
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
        "body_text_head": "document.body ? document.body.innerText.slice(0,150) : ''",
    }.items():
        try:
            state[k] = page.evaluate(expr)
        except Exception as e:
            state[k] = f"<ERR {type(e).__name__}: {str(e)[:100]}>"
    log("state", json.dumps(state, ensure_ascii=False)[:1500])
    try:
        page.screenshot(path=str(OUT / "B.png"), timeout=8000)
    except Exception as e:
        log("shot-err", repr(e)[:150])
    try:
        ctx.close()
    except Exception:
        pass

print("DONE")
