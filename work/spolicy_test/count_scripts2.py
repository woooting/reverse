# -*- coding: utf-8 -*-
"""实验 I：hook 生效后，统计 Debugger.scriptParsed 事件数量（验证 devtools 卡死是否由脚本洪泛导致）"""
import sys, time, json, urllib.parse, shutil
from pathlib import Path
from playwright.sync_api import sync_playwright

sys.stdout.reconfigure(encoding="utf-8", errors="replace")

BASE = Path(__file__).parent
OUT = BASE / "out"
OUT.mkdir(exist_ok=True)
LOG_PATH = OUT / "count_scripts2.log"
PROFILE = OUT / "profile_count2"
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
    const NOOP = function () {};
    const DEBUG_ONLY = /^\s*debugger\s*;?\s*$/;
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
        if (args && args.length) {
          const code = args[args.length - 1];
          if (typeof code === 'string' && DEBUG_ONLY.test(code)) return NOOP;
        }
        return Reflect.apply(target, thisArg, patchArgs(args));
      },
      construct(target, args, newTarget) {
        if (args && args.length) {
          const code = args[args.length - 1];
          if (typeof code === 'string' && DEBUG_ONLY.test(code)) return NOOP;
        }
        return Reflect.construct(target, patchArgs(args), newTarget);
      }
    };
    const P = new Proxy(OrigFunction, handler);
    Object.defineProperty(Function.prototype, 'constructor', { value: P, writable: true, enumerable: false, configurable: true });
    Object.defineProperty(window, 'Function', { value: P, writable: true, enumerable: false, configurable: true });
    window.__hook_installed = true;
  } catch (e) { window.__hook_error = String(e); }
})();
"""

if PROFILE.exists():
    shutil.rmtree(PROFILE, ignore_errors=True)
PROFILE.mkdir(parents=True, exist_ok=True)

script_events = []
paused = []

with sync_playwright() as p:
    ctx = p.chromium.launch_persistent_context(
        str(PROFILE), channel="chrome", headless=False, locale="zh-CN",
        viewport={"width": 1600, "height": 900},
    )
    ctx.add_init_script(HOOK_JS)
    page = ctx.pages[0] if ctx.pages else ctx.new_page()
    page.set_default_timeout(4000)
    page.set_default_navigation_timeout(30000)
    page.on("pageerror", lambda e: log("pageerror", str(e)[:200]))
    page.on("console", lambda m: log("console", f"[{m.type}] {m.text[:150]}"))

    cdp = ctx.new_cdp_session(page)
    cdp.on("Debugger.scriptParsed", lambda ev: script_events.append((time.time(), ev.get("url", ""), ev.get("scriptId"))))
    cdp.on("Debugger.paused", lambda ev: paused.append(ev))
    cdp.send("Debugger.enable")
    log("action", "hook + Debugger.enable; goto commit")

    t0 = time.time()
    page.goto(URL, wait_until="commit", timeout=30000)
    log("goto", "commit ok")

    last_count = 0
    for sec in range(1, 11):
        page.wait_for_timeout(1000)
        total = len(script_events)
        new = total - last_count
        last_count = total
        # 统计其中空 url（VM 脚本）的数量
        vm_total = sum(1 for e in script_events if not e[1])
        log("sec", f"{sec}s: scriptParsed +{new} (total {total}, VM/no-url {vm_total}), paused={len(paused)}")
        while paused:
            paused.pop(0)

    log("state", json.dumps({
        "title": page.title(),
        "readyState": page.evaluate("document.readyState"),
        "text_len": page.evaluate("document.body ? document.body.innerText.length : -1"),
        "hook": page.evaluate("window.__hook_installed === true"),
        "scriptParsed_total": len(script_events),
        "vm_scripts": sum(1 for e in script_events if not e[1]),
    }, ensure_ascii=False)[:500])

    try:
        cdp.send("Debugger.disable")
    except Exception:
        pass
    try:
        ctx.close()
    except Exception:
        pass

print("DONE")
