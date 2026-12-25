# -*- coding: utf-8 -*-
"""实验 C：第一次暂停时，在 s 帧作用域上解码字符串 / 探查变量"""
import sys, time, json, urllib.parse, shutil
from pathlib import Path
from playwright.sync_api import sync_playwright

sys.stdout.reconfigure(encoding="utf-8", errors="replace")

BASE = Path(__file__).parent
OUT = BASE / "out"
OUT.mkdir(exist_ok=True)
LOG_PATH = OUT / "probe1.log"
PROFILE = OUT / "profile_probe"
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

def cdp_eval(cdp, frame_id, expr):
    try:
        r = cdp.send("Debugger.evaluateOnCallFrame", {
            "callFrameId": frame_id, "expression": expr, "returnByValue": True, "silent": True,
        })
        res = r.get("result", {})
        if "value" in res:
            return res["value"]
        if r.get("exceptionDetails"):
            return "<EXC " + str(r["exceptionDetails"].get("text")) + ": " + str(r["exceptionDetails"].get("exception", {}).get("description", ""))[:150] + ">"
        return res.get("description", res.get("type"))
    except Exception as e:
        return f"<EVAL-ERR {type(e).__name__}: {str(e)[:120]}>"

EXPRS = [
    ("e_val", 'typeof e + " | " + e'),
    ("i_type", '(() => { try { return "typeof=" + typeof i + " | str=" + String(i).slice(0,120) + " | keys=" + (i ? Object.keys(i).slice(0,40).join(",") : "") } catch(err){ return "E:"+err.message } })()'),
    ("n_keys", '(() => { try { return Object.keys(n).join(",") } catch(err){ return "E:"+err.message } })()'),
    ("dec_u", 'u(0,491,"#t^$")'),
    ("dec_t", 't(0,-370,0,-277,"9tv%")'),
    ("dec_a", 'a(0,"xr0%",0,451)'),
    ("dec_c", 'c(0,-241,0,0,"n4eG")'),
    ("dec_all", '[u(0,491,"#t^$"), t(0,-370,0,-277,"9tv%"), a(0,"xr0%",0,451), c(0,-241,0,0,"n4eG")].join(" | ")'),
    ("i_prop", '(() => { try { const k = u(0,491,"#t^$"); return "k=" + k + " | type=" + typeof i[k] + " | val=" + String(i[k]).slice(0,150) } catch(err){ return "E:"+err.message } })()'),
    ("i_prop2", '(() => { try { const k = t(0,-370,0,-277,"9tv%"); return "k=" + k + " | type=" + typeof i[k] + " | val=" + String(i[k]).slice(0,120) } catch(err){ return "E:"+err.message } })()'),
    ("func_check", 'typeof Function + " | " + String(Function.prototype.constructor).slice(0,100)'),
    ("eval_check", 'typeof eval + " | " + String(eval).slice(0,100)'),
    ("n_member", '(() => { try { const v = n[a(0,"xr0%",0,451)]; return typeof v + " | " + String(v).slice(0,150) } catch(err){ return "E:"+err.message } })()'),
    ("this_type", 'typeof this + " | " + String(this).slice(0,80)'),
]

paused_events = []
probed = [False]

def do_probe(cdp, ev):
    frames = ev.get("callFrames", [])
    log("PROBE", f"frames={len(frames)}")
    for fi in (0, 1, 2):
        if fi >= len(frames):
            continue
        f = frames[fi]
        log("PROBE-frame", f"#{fi} fn={f.get('functionName')!r} col={f.get('location',{}).get('columnNumber')} id={f.get('callFrameId')[:40]}")
        if fi == 1:
            for name, expr in EXPRS:
                v = cdp_eval(cdp, f["callFrameId"], expr)
                log("PROBE-val", f"frame1 [{name}] => {str(v)[:400]}")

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
    log("action", "[C] Debugger.enable; goto commit")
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
            log("wait-err", repr(e)[:150])
            time.sleep(0.25)
        while paused_events:
            ev = paused_events.pop(0)
            if not probed[0]:
                probed[0] = True
                do_probe(cdp, ev)
                try:
                    # 让页面别再被卡住：跳过后续暂停并 resume
                    cdp.send("Debugger.setSkipAllPauses", {"skip": True})
                except Exception as e:
                    log("skip-err", repr(e)[:150])
            try:
                cdp.send("Debugger.resume")
            except Exception as e:
                log("resume-err", repr(e)[:150])
        if probed[0] and not paused_events:
            # 探针完成，再等一小会儿确保页面继续加载
            deadline = min(deadline, time.time() + 3)

    try:
        cdp.send("Debugger.resume")
    except Exception:
        pass
    try:
        cdp.send("Debugger.disable")
    except Exception:
        pass
    time.sleep(2)

    try:
        state = {
            "title": page.title(),
            "readyState": page.evaluate("document.readyState"),
            "body_text_len": page.evaluate("document.body ? document.body.innerText.length : -1"),
        }
        log("state", json.dumps(state, ensure_ascii=False)[:500])
    except Exception as e:
        log("state-err", repr(e)[:200])
    try:
        ctx.close()
    except Exception:
        pass

print("DONE")
