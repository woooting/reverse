# -*- coding: utf-8 -*-
"""实验 F：无 DevTools、无 Debugger 域，普通用户视角；用 Profiler 采样看 s 是否执行"""
import sys, time, json, urllib.parse, shutil
from pathlib import Path
from playwright.sync_api import sync_playwright

sys.stdout.reconfigure(encoding="utf-8", errors="replace")

BASE = Path(__file__).parent
OUT = BASE / "out"
OUT.mkdir(exist_ok=True)
LOG_PATH = OUT / "profile_s.log"
PROFILE = OUT / "profile_f"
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
    page.on("request", lambda r: log("request", f"{r.resource_type} {r.url[:120]}"))

    cdp = ctx.new_cdp_session(page)
    cdp.send("Profiler.enable")
    cdp.send("Profiler.setSamplingInterval", {"interval": 100})
    cdp.send("Profiler.start")
    log("action", "[F] Profiler.start (NO Debugger domain, NO DevTools)")

    try:
        page.goto(URL, wait_until="commit", timeout=30000)
        log("goto-commit", "ok")
    except Exception as e:
        log("goto-error", repr(e)[:200])

    # 等页面加载完成
    deadline = time.time() + 8
    while time.time() < deadline:
        try:
            page.wait_for_timeout(250)
        except Exception:
            time.sleep(0.25)
        try:
            if page.evaluate("document.readyState") == "complete":
                break
        except Exception:
            pass

    try:
        res = cdp.send("Profiler.stop")
        prof = res.get("profile", {})
        (OUT / "profile_s.json").write_text(json.dumps(prof, ensure_ascii=False), encoding="utf-8")
        nodes = prof.get("nodes", [])
        log("profile", f"nodes={len(nodes)} samples={len(prof.get('samples', []))}")

        # 汇总同名函数（functionName + url + col）
        agg = {}
        for n in nodes:
            cf = n.get("callFrame", {})
            key = (cf.get("functionName", ""), (cf.get("url") or "").split("/")[-1][:40], cf.get("columnNumber"))
            agg.setdefault(key, {"hits": 0, "node": n})
            agg[key]["hits"] += n.get("hitCount", 0)
        top = sorted(agg.items(), key=lambda x: -x[1]["hits"])[:40]
        for (fn, url, col), v in top:
            log("hot", f"hits={v['hits']:5d} fn={fn!r} url={url} col={col}")

        # 找 s 及其调用者
        interesting = [n for n in nodes if n.get("callFrame", {}).get("functionName") in ("s", "yzPgf", "o$5", "ouSDb", "n") or (n.get("callFrame", {}).get("columnNumber") in (760709, 757209, 761854, 736690, 735997))]
        for n in interesting[:20]:
            cf = n.get("callFrame", {})
            log("node", f"id={n['id']} fn={cf.get('functionName')!r} url={(cf.get('url') or '')[-30:]} line={cf.get('lineNumber')} col={cf.get('columnNumber')} hits={n.get('hitCount')} children={n.get('children', [])[:10]}")
    except Exception as e:
        log("profiler-err", repr(e)[:300])

    try:
        st = {
            "title": page.title(), "readyState": page.evaluate("document.readyState"),
            "body_text_len": page.evaluate("document.body ? document.body.innerText.length : -1"),
        }
        log("state", json.dumps(st, ensure_ascii=False)[:500])
    except Exception as e:
        log("state-err", repr(e)[:200])

    try:
        ctx.close()
    except Exception:
        pass

print("DONE")
