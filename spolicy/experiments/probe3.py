# -*- coding: utf-8 -*-
"""实验 C3：在暂停帧对 s 源码里候选解码调用求值，输出 dec_map.json"""
import sys, time, re, json, urllib.parse, shutil
from pathlib import Path
from playwright.sync_api import sync_playwright

sys.stdout.reconfigure(encoding="utf-8", errors="replace")

BASE = Path(__file__).parent
OUT = BASE / "out"
OUT.mkdir(exist_ok=True)
LOG_PATH = OUT / "probe3.log"
PROFILE = OUT / "profile_probe3"
URL = "https://www.spolicy.com/typePolicy?id=6&name=" + urllib.parse.quote("公示公告")

def log(kind, msg):
    line = f"[{time.strftime('%H:%M:%S')}] {kind}: {msg}"
    print(line, flush=True)
    with open(LOG_PATH, "a", encoding="utf-8") as f:
        f.write(line + "\n")
LOG_PATH.write_text("", encoding="utf-8")

src = (OUT / "s_source.js").read_text(encoding="utf-8")
cands = sorted(set(re.findall(r'(?<![\w$.])[a-zA-Z_$][\w$]*\((?:[^()"]|"[^"]*")*\)', src)))
white = ("t", "a", "u", "c", "r", "l", "o")
cands = [c for c in cands if c.split("(")[0] in white and '"' in c]
log("cands", f"n={len(cands)}")
for c in cands:
    log("cand", c)

if PROFILE.exists():
    shutil.rmtree(PROFILE, ignore_errors=True)
PROFILE.mkdir(parents=True, exist_ok=True)

def cdp_eval_raw(cdp, frame_id, expr):
    try:
        r = cdp.send("Debugger.evaluateOnCallFrame", {
            "callFrameId": frame_id, "expression": expr, "returnByValue": True, "silent": True,
        })
        if r.get("exceptionDetails"):
            exc = r["exceptionDetails"]
            return None, f"EXC {exc.get('text')}: {str(exc.get('exception', {}).get('description', ''))[:200]}"
        res = r.get("result", {})
        if "value" in res:
            return res["value"], None
        return res.get("description"), None
    except Exception as e:
        return None, f"SEND-ERR {type(e).__name__}: {str(e)[:150]}"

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
    cdp = ctx.new_cdp_session(page)
    cdp.on("Debugger.paused", lambda ev: paused_events.append(ev))
    cdp.send("Debugger.enable")
    try:
        page.goto(URL, wait_until="commit", timeout=30000)
    except Exception as e:
        log("goto-error", repr(e)[:200])

    dec_map = {}
    deadline = time.time() + 12
    while time.time() < deadline:
        try:
            page.wait_for_timeout(250)
        except Exception:
            time.sleep(0.25)
        while paused_events:
            ev = paused_events.pop(0)
            if not done[0]:
                done[0] = True
                frames = ev.get("callFrames", [])
                if len(frames) >= 2:
                    fid = frames[1]["callFrameId"]
                    log("probe", f"frame1 fn={frames[1].get('functionName')} col={frames[1].get('location',{}).get('columnNumber')}")
                    for c in cands:
                        val, err = cdp_eval_raw(cdp, fid, c)
                        dec_map[c] = {"val": val, "err": err}
                        log("dec", f"{c!r} => {val!r}" + (f"  [{err}]" if err else ""))
                    (OUT / "dec_map.json").write_text(json.dumps(dec_map, ensure_ascii=False, indent=1), encoding="utf-8")
                try:
                    cdp.send("Debugger.setSkipAllPauses", {"skip": True})
                except Exception:
                    pass
            try:
                cdp.send("Debugger.resume")
            except Exception:
                pass
        if done[0] and not paused_events:
            deadline = min(deadline, time.time() + 2)

    try:
        cdp.send("Debugger.disable")
    except Exception:
        pass
    time.sleep(1)
    try:
        ctx.close()
    except Exception:
        pass

print("DONE", len(dec_map))
