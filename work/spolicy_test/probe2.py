# -*- coding: utf-8 -*-
"""实验 C2：暂停帧中 dump s.toString()、字符串表 i、对象 n"""
import sys, time, json, urllib.parse, shutil
from pathlib import Path
from playwright.sync_api import sync_playwright

sys.stdout.reconfigure(encoding="utf-8", errors="replace")

BASE = Path(__file__).parent
OUT = BASE / "out"
OUT.mkdir(exist_ok=True)
LOG_PATH = OUT / "probe2.log"
PROFILE = OUT / "profile_probe2"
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

def cdp_eval_raw(cdp, frame_id, expr):
    r = cdp.send("Debugger.evaluateOnCallFrame", {
        "callFrameId": frame_id, "expression": expr, "returnByValue": True, "silent": True,
    })
    if r.get("exceptionDetails"):
        exc = r["exceptionDetails"]
        return None, f"EXC {exc.get('text')}: {str(exc.get('exception', {}).get('description', ''))[:300]}"
    return r.get("result", {}).get("value"), None

paused_events = []
done = [False]

with sync_playwright() as p:
    ctx = p.chromium.launch_persistent_context(
        str(PROFILE), channel="chrome", headless=False, locale="zh-CN",
        viewport={"width": 1600, "height": 900},
    )
    page = ctx.pages[0] if ctx.pages else ctx.new_page()
    page.set_default_timeout(3000)
    page.set_default_navigation_timeout(30000)
    page.on("pageerror", lambda e: log("pageerror", str(e)[:300]))

    cdp = ctx.new_cdp_session(page)
    cdp.on("Debugger.paused", lambda ev: paused_events.append(ev))
    cdp.send("Debugger.enable")
    log("action", "[C2] Debugger.enable; goto commit")
    try:
        resp = page.goto(URL, wait_until="commit", timeout=30000)
        log("goto-commit", f"status={resp.status if resp else None}")
    except Exception as e:
        log("goto-error", repr(e)[:300])

    deadline = time.time() + 12
    while time.time() < deadline:
        try:
            page.wait_for_timeout(250)
        except Exception as e:
            time.sleep(0.25)
        while paused_events:
            ev = paused_events.pop(0)
            if not done[0]:
                done[0] = True
                frames = ev.get("callFrames", [])
                if len(frames) >= 2:
                    fid = frames[1]["callFrameId"]
                    log("probe", f"frame1 fn={frames[1].get('functionName')} col={frames[1].get('location',{}).get('columnNumber')}")
                    val, err = cdp_eval_raw(cdp, fid, "s.toString()")
                    if err:
                        log("s-source-err", err)
                    else:
                        (OUT / "s_source.js").write_text(val, encoding="utf-8")
                        log("s-source", f"saved len={len(val)}")
                    val, err = cdp_eval_raw(cdp, fid, "(() => { const o = {}; for (const k of Object.keys(i)) { const v = i[k]; o[k] = (typeof v === 'function') ? 'FN: ' + Function.prototype.toString.call(v).slice(0,300) : String(v); } return JSON.stringify(o); })()")
                    if err:
                        log("i-table-err", err)
                    else:
                        (OUT / "string_table.json").write_text(val, encoding="utf-8")
                        log("i-table", f"saved len={len(val)}")
                    val, err = cdp_eval_raw(cdp, fid, "(() => { const o = {}; for (const k of Object.keys(n)) { const v = n[k]; o[k] = typeof v + ' :: ' + (typeof v === 'function' ? Function.prototype.toString.call(v).slice(0,250) : String(v).slice(0,250)); } return JSON.stringify(o); })()")
                    if err:
                        log("n-table-err", err)
                    else:
                        (OUT / "n_table.json").write_text(val, encoding="utf-8")
                        log("n-table", f"saved len={len(val)}")
                    val, err = cdp_eval_raw(cdp, fid, "JSON.stringify(Object.keys(this && this.window ? this : globalThis).length)")
                    log("misc", f"keys => {val} {err or ''}")
                try:
                    cdp.send("Debugger.setSkipAllPauses", {"skip": True})
                except Exception as e:
                    log("skip-err", repr(e)[:150])
            try:
                cdp.send("Debugger.resume")
            except Exception:
                pass
        if done[0] and not paused_events:
            deadline = min(deadline, time.time() + 2)

    try:
        cdp.send("Debugger.resume")
    except Exception:
        pass
    try:
        cdp.send("Debugger.disable")
    except Exception:
        pass
    time.sleep(1)
    try:
        ctx.close()
    except Exception:
        pass

print("DONE")
