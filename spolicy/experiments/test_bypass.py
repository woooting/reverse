# -*- coding: utf-8 -*-
"""实验 H：两种绕过方案实测
   H1: init script 注入 Function Proxy（apply+construct trap），拦 debugger 字符串
   H2: route 拦截 index js 响应，在 s 函数入口插入 return; 短路
   两个实验都在 Debugger.enable（无 DevTools UI）下跑，看是否 0 暂停且页面正常。
"""
import sys, time, json, urllib.parse, shutil
from pathlib import Path
from playwright.sync_api import sync_playwright

sys.stdout.reconfigure(encoding="utf-8", errors="replace")

BASE = Path(__file__).parent
OUT = BASE / "out"
OUT.mkdir(exist_ok=True)
LOG_PATH = OUT / "test_bypass.log"
URL = "https://www.spolicy.com/typePolicy?id=6&name=" + urllib.parse.quote("公示公告")

def log(kind, msg):
    line = f"[{time.strftime('%H:%M:%S')}] {kind}: {msg}"
    print(line, flush=True)
    with open(LOG_PATH, "a", encoding="utf-8") as f:
        f.write(line + "\n")
LOG_PATH.write_text("", encoding="utf-8")

HOOK_JS = r"""
(() => {
  try {
    const OrigFunction = Function;
    function patchArgs(args) {
      if (!args || !args.length) return args;
      const last = args[args.length - 1];
      if (typeof last === 'string' && last.indexOf('debugger') !== -1) {
        const arr = Array.prototype.slice.call(args);
        arr[arr.length - 1] = last.replace(/debugger/g, '');
        return arr;
      }
      return args;
    }
    const handler = {
      apply(target, thisArg, args) {
        return Reflect.apply(target, thisArg, patchArgs(args));
      },
      construct(target, args, newTarget) {
        return Reflect.construct(target, patchArgs(args), newTarget);
      }
    };
    const P = new Proxy(OrigFunction, handler);
    Object.defineProperty(Function.prototype, 'constructor', {
      value: P, writable: true, enumerable: false, configurable: true
    });
    Object.defineProperty(window, 'Function', {
      value: P, writable: true, enumerable: false, configurable: true
    });
    window.__hook_installed = true;
  } catch (e) {
    window.__hook_error = String(e);
  }
})();
"""

def run_round(name, profile_name, setup=None, route_body=None):
    profile = OUT / profile_name
    if profile.exists():
        shutil.rmtree(profile, ignore_errors=True)
    profile.mkdir(parents=True, exist_ok=True)
    paused = []
    with sync_playwright() as p:
        ctx = p.chromium.launch_persistent_context(
            str(profile), channel="chrome", headless=False, locale="zh-CN",
            viewport={"width": 1600, "height": 900},
        )
        if setup:
            setup(ctx)
        page = ctx.pages[0] if ctx.pages else ctx.new_page()
        page.set_default_timeout(4000)
        page.set_default_navigation_timeout(30000)
        page.on("console", lambda m: log(name + "-console", f"[{m.type}] {m.text[:200]}"))
        page.on("pageerror", lambda e: log(name + "-pageerror", str(e)[:300]))
        if route_body is not None:
            def handler(route):
                if "index-42e51312.js" in route.request.url:
                    log(name + "-route", f"fulfilled patched js len={len(route_body)}")
                    route.fulfill(status=200, content_type="application/javascript", body=route_body)
                else:
                    route.continue_()
            page.route("**/assets/index-42e51312.js", handler)

        cdp = ctx.new_cdp_session(page)
        cdp.on("Debugger.paused", lambda ev: paused.append(ev))
        cdp.send("Debugger.enable")
        log(name, "goto commit (Debugger.enable, no DevTools UI)")
        try:
            resp = page.goto(URL, wait_until="commit", timeout=30000)
            log(name + "-goto", f"status={resp.status if resp else None}")
        except Exception as e:
            log(name + "-goto-err", repr(e)[:200])

        handled = 0
        deadline = time.time() + 10
        while time.time() < deadline:
            try:
                page.wait_for_timeout(300)
            except Exception:
                time.sleep(0.3)
            while paused:
                ev = paused.pop(0)
                handled += 1
                fr = ev.get("callFrames", [])
                log(name + "-PAUSED", f"#{handled} frames={len(fr)} top={fr[0].get('functionName') if fr else None} col1={fr[1].get('location',{}).get('columnNumber') if len(fr)>1 else None}")
                try:
                    cdp.send("Debugger.resume")
                except Exception:
                    pass
                if handled >= 3:
                    try:
                        cdp.send("Debugger.setSkipAllPauses", {"skip": True})
                    except Exception:
                        pass

        try:
            st = {
                "title": page.title(),
                "readyState": page.evaluate("document.readyState"),
                "text_len": page.evaluate("document.body ? document.body.innerText.length : -1"),
                "hook_installed": page.evaluate("window.__hook_installed === true"),
                "hook_error": page.evaluate("window.__hook_error || null"),
                "fn_is_proxy_check": page.evaluate("String(Function).slice(0,60)"),
                "paused_total": handled,
            }
            log(name + "-state", json.dumps(st, ensure_ascii=False)[:800])
        except Exception as e:
            log(name + "-state-err", repr(e)[:200])
        try:
            page.screenshot(path=str(OUT / f"{name}.png"), timeout=8000)
        except Exception as e:
            log(name + "-shot-err", repr(e)[:120])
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

# ---------- H1: Function Proxy hook ----------
log("H1", "========== H1: Function Proxy hook via add_init_script ==========")
run_round("H1", "profile_h1", setup=lambda ctx: ctx.add_init_script(HOOK_JS))

# ---------- H2: patch s() entry ----------
log("H2", "========== H2: patch s() entry with return; ==========")
src = (OUT / "index-online.js").read_text(encoding="utf-8")
pos = src.find("function s(e){", 757000)
log("H2", f"function s entry at {pos}; context={src[pos:pos+60]!r}")
patched = src[:pos + len("function s(e){")] + "return;" + src[pos + len("function s(e){"):]
(OUT / "index-patched-s.js").write_text(patched, encoding="utf-8")
log("H2", f"patched len={len(patched)} (orig {len(src)})")
run_round("H2", "profile_h2", route_body=patched)

print("DONE")
