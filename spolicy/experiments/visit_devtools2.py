# -*- coding: utf-8 -*-
"""实验 A2：DevTools 打开状态下，用 CDP Debugger.paused 自动抓暂停现场并 resume"""
import sys, time, json, urllib.parse, shutil
from pathlib import Path
from playwright.sync_api import sync_playwright

sys.stdout.reconfigure(encoding="utf-8", errors="replace")

BASE = Path(__file__).parent
OUT = BASE / "out"
OUT.mkdir(exist_ok=True)
LOG_PATH = OUT / "visit_devtools2.log"
PROFILE = OUT / "profile_dt"

URL = "https://www.spolicy.com/typePolicy?id=6&name=" + urllib.parse.quote("公示公告")

log_lines = []
def log(kind, msg):
    line = f"[{time.strftime('%H:%M:%S')}] {kind}: {msg}"
    print(line, flush=True)
    log_lines.append(line)
    try:
        with open(LOG_PATH, "a", encoding="utf-8") as f:
            f.write(line + "\n")
    except Exception:
        pass

LOG_PATH.write_text("", encoding="utf-8")

if PROFILE.exists():
    shutil.rmtree(PROFILE, ignore_errors=True)
PROFILE.mkdir(parents=True, exist_ok=True)

requests_log = []
scripts_map = {}
paused_events = []

def attach_logging(page, tag):
    page.on("console", lambda m: log(tag + "-console", f"[{m.type}] {m.text[:300]}"))
    page.on("pageerror", lambda e: log(tag + "-pageerror", str(e)[:500]))
    page.on("dialog", lambda d: (log(tag + "-dialog", f"{d.type}: {d.message[:200]}"), d.dismiss()))
    page.on("crash", lambda: log(tag + "-crash", "page crashed"))
    page.on("close", lambda: log(tag + "-close", "page closed"))
    page.on("framenavigated", lambda f: log(tag + "-navigate", f"main={f == page.main_frame} url={f.url[:200]}"))
    page.on("worker", lambda w: log(tag + "-worker", w.url))

    def on_request(r):
        requests_log.append({"t": time.strftime("%H:%M:%S"), "method": r.method, "url": r.url, "type": r.resource_type})
        log(tag + "-request", f"{r.method} {r.resource_type} {r.url[:200]}")
    page.on("request", on_request)
    page.on("response", lambda r: log(tag + "-response", f"{r.status} {r.request.resource_type} {r.url[:200]}"))
    page.on("requestfailed", lambda r: log(tag + "-requestfailed", f"{r.url[:200]} -> {r.failure}"))

def cdp_eval(cdp, frame_id, expr):
    try:
        r = cdp.send("Debugger.evaluateOnCallFrame", {
            "callFrameId": frame_id,
            "expression": expr,
            "returnByValue": True,
            "silent": True,
        })
        res = r.get("result", {})
        if "value" in res:
            return res["value"]
        return res.get("description") or res.get("type") or str(r.get("exceptionDetails", ""))[:200]
    except Exception as e:
        return f"<EVAL-ERR {type(e).__name__}: {str(e)[:120]}>"

def inspect_and_resume(cdp, ev, idx):
    frames = ev.get("callFrames", [])
    log("PAUSED", f"#{idx} reason={ev.get('reason')} data={ev.get('data')} hitBreakpoints={ev.get('hitBreakpoints')} frames={len(frames)}")
    for i, f in enumerate(frames[:10]):
        loc = f.get("location", {})
        sid = loc.get("scriptId")
        url = scripts_map.get(sid, "?")
        chain = f.get("scopeChain", [])
        log("PAUSED-frame", f"#{i} fn={f.get('functionName')!r} url={url} sid={sid} line={loc.get('lineNumber')} col={loc.get('columnNumber')} "
                            f"scopes={[(s.get('type'), s.get('name'), s.get('object', {}).get('className')) for s in chain]}")

    for i, f in enumerate(frames[:4]):
        fid = f.get("callFrameId")
        for expr in [
            "typeof this",
            "(() => { try { return Object.keys(this || {}).slice(0,40).join(',') } catch(e){ return 'E:'+e } })()",
            "typeof script !== 'undefined' ? (script && script.src ? script.src : String(script).slice(0,150)) : 'NO script'",
            "(() => { try { return typeof f !== 'undefined' ? 'f keys=' + Object.keys(f).slice(0,30).join(',') : 'no f' } catch(e){ return 'E:'+e } })()",
        ]:
            v = cdp_eval(cdp, fid, expr)
            log("PAUSED-eval", f"frame{i} [{expr[:60]}] => {str(v)[:250]}")

    # 对前 2 帧的 local/closure/block 作用域枚举属性
    for i, f in enumerate(frames[:2]):
        for si, sc in enumerate(f.get("scopeChain", [])):
            if sc.get("type") not in ("local", "closure", "block"):
                continue
            obj = sc.get("object", {})
            oid = obj.get("objectId")
            if not oid:
                continue
            try:
                props = cdp.send("Runtime.getProperties", {"objectId": oid, "ownProperties": True, "generatePreview": False})
                plist = props.get("result", [])
                items = []
                for p in plist[:30]:
                    v = p.get("value", {})
                    desc = v.get("description") if v.get("description") is not None else v.get("value")
                    if desc is None:
                        desc = v.get("type")
                    items.append(f"{p.get('name')}={str(desc)[:70]}")
                log("PAUSED-scope", f"frame{i} scope{si} {sc.get('type')}({sc.get('name')}) n={len(plist)}: " + "; ".join(items)[:800])
            except Exception as e:
                log("PAUSED-scope-err", repr(e)[:200])

    try:
        cdp.send("Debugger.resume")
        log("PAUSED", f"#{idx} resumed via CDP")
    except Exception as e:
        log("PAUSED-resume-err", repr(e)[:200])

def collect_state(page, tag):
    state = {}
    probes = {
        "url": "location.href",
        "title": "document.title",
        "readyState": "document.readyState",
        "body_text_len": "document.body ? document.body.innerText.length : -1",
        "body_html_len": "document.body ? document.body.innerHTML.length : -1",
        "body_text_head": "document.body ? document.body.innerText.slice(0,200) : ''",
        "scripts_count": "document.scripts.length",
    }
    for k, expr in probes.items():
        try:
            state[k] = page.evaluate(expr)
        except Exception as e:
            state[k] = f"<ERR {type(e).__name__}: {str(e)[:100]}>"
    log(tag + "-state", json.dumps(state, ensure_ascii=False)[:2000])
    try:
        shot = OUT / f"{tag}.png"
        page.screenshot(path=str(shot), timeout=8000)
        log(tag + "-screenshot", str(shot))
    except Exception as e:
        log(tag + "-screenshot-error", repr(e)[:200])
    try:
        html = page.content()
        (OUT / f"{tag}.html").write_text(html, encoding="utf-8", errors="replace")
        log(tag + "-html", f"saved len={len(html)}")
    except Exception as e:
        log(tag + "-html-error", repr(e)[:200])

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
    attach_logging(page, "A")

    cdp = ctx.new_cdp_session(page)
    cdp.on("Debugger.scriptParsed", lambda ev: scripts_map.__setitem__(ev.get("scriptId"), ev.get("url") or f"<no-url scriptId={ev.get('scriptId')} len={len(ev.get('hash',''))}>"))
    cdp.on("Debugger.paused", lambda ev: paused_events.append(ev))
    cdp.send("Debugger.enable")
    log("action", "CDP Debugger.enable done; goto with wait_until=commit")
    try:
        resp = page.goto(URL, wait_until="commit", timeout=45000)
        log("goto-commit", f"status={resp.status if resp else None} url={page.url[:200]}")
    except Exception as e:
        log("goto-error", repr(e)[:300])

    handled = 0
    deadline = time.time() + 20
    while time.time() < deadline:
        try:
            page.wait_for_timeout(300)
        except Exception as e:
            log("wait-err", repr(e)[:200])
            time.sleep(0.3)
        while handled < len(paused_events):
            ev = paused_events[handled]
            handled += 1
            inspect_and_resume(cdp, ev, handled)
        if handled >= 5:
            # 多次暂停后停止自动处理，直接进入状态收集
            break

    log("action", f"paused_events total={len(paused_events)} handled={handled}")
    collect_state(page, "A2")
    try:
        ctx.close()
    except Exception as e:
        log("close-error", repr(e)[:200])

(OUT / "visit_devtools2_requests.json").write_text(json.dumps(requests_log, ensure_ascii=False, indent=1), encoding="utf-8")
print("DONE, log:", LOG_PATH)
