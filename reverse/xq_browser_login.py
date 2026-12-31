# -*- coding: utf-8 -*-
"""有头浏览器自动登录雪球：自动填手机号/密码 + 自动识别缺口 + 拟人拖滑块。

用法：
  python xq_browser_login.py -phone 138xxxx -password 'xxx'
  python xq_browser_login.py -phone 138xxxx -password 'xxx' --cdp http://127.0.0.1:9222
  （--cdp：接管手动启动的真实 Chrome，更干净：
     chrome.exe --remote-debugging-port=9222 --user-data-dir="C:\\chrome-profile-debug"）

流程：打开雪球 → 账号密码登录 tab → 填手机号/密码 → 勾协议 → 提交 → geetest iframe
→ 读 canvas 算缺口 → CDP mouse 拟人拖动滑块 → 等页面自动二次提交登录 → 打印响应与 cookie。
"""
import argparse
import base64
import io
import json
import random
import sys
import time
from pathlib import Path

import re

from PIL import Image
from playwright.sync_api import sync_playwright

sys.path.insert(0, ".")
sys.stdout.reconfigure(encoding="utf-8")
from gen_wc import find_gap_x, unscramble
from bezier_track import gen_track_bezier_human


def log(*a):
    print(*a, flush=True)


def human_sleep(a, b):
    time.sleep(random.uniform(a, b))


def click_agree(page):
    """点击登录表单里“阅读并同意”前面的自定义复选框。"""
    res = page.evaluate(
        """() => {
        const nodes = [...document.querySelectorAll('*')];
        for (const el of nodes) {
          if (el.children.length > 0) continue;
          if (!el.textContent || !el.textContent.includes('阅读并同意')) continue;
          // 文本节点前面的元素 = 复选框
          for (const n of el.childNodes) {
            if (n.nodeType === 3 && n.textContent.includes('阅读并同意')) {
              let sib = n.previousSibling;
              while (sib && sib.nodeType !== 1) sib = sib.previousSibling;
              if (sib) { sib.click(); return 'clicked-sibling'; }
            }
          }
          if (el.previousElementSibling) {
            el.previousElementSibling.click();
            return 'clicked-prev-el';
          }
        }
        return 'not-found';
    }"""
    )
    page.wait_for_timeout(150)
    return res


def find_slider_frame(page, timeout=20):
    deadline = time.time() + timeout
    while time.time() < deadline:
        for fr in page.frames:
            try:
                if fr.locator(".geetest_slider_button:visible").count() > 0:
                    return fr
            except Exception:
                pass
        page.wait_for_timeout(200)
    return None


def read_gap_from_canvas(page, timeout=6):
    """扫描所有 frame 的 canvas，优先用 canvas_bg/canvas_fullbg 像素算缺口。"""
    deadline = time.time() + timeout
    diag = []
    while time.time() < deadline:
        for fr in page.frames:
            try:
                info = fr.evaluate(
                    """() => {
                    const out = [];
                    for (const c of document.querySelectorAll('canvas')) {
                      let url = '', err = '';
                      try { url = c.toDataURL('image/png'); } catch (e) { err = e.name; }
                      const r = c.getBoundingClientRect();
                      out.push({ cls: String(c.className || ''), w: c.width, h: c.height,
                                 rw: r.width, rh: r.height, ulen: url.length, url: url, err: err });
                    }
                    return out;
                }"""
                )
            except Exception as e:
                diag.append(("evalerr", str(e)))
                continue
            if not info:
                continue
            diag.append(
                (fr.url[:80], [(c["cls"], c["w"], c["h"], c["ulen"], c["err"]) for c in info[:6]])
            )
            bg = next((c for c in info if "canvas_bg" in c["cls"]), None)
            fbg = next((c for c in info if "canvas_fullbg" in c["cls"]), None)
            if not bg or not fbg:
                continue
            if bg["ulen"] < 1000 or fbg["ulen"] < 1000:
                continue
            try:
                img1 = Image.open(io.BytesIO(base64.b64decode(bg["url"].split(",", 1)[1])))
                img2 = Image.open(io.BytesIO(base64.b64decode(fbg["url"].split(",", 1)[1])))
                gap_x = find_gap_x(img1, img2)
                if 0 < gap_x < img1.width:
                    scale = (bg["rw"] / bg["w"]) if bg["w"] else 1.0
                    return gap_x, scale, img1.width
            except Exception as e:
                diag.append(("decodeerr", str(e)))
        time.sleep(0.15)
    log("[*] canvas 方式未命中，诊断:", diag[:3])
    return None


def read_gap_from_network(page, ctx, fr, slide_resps, timeout=8):
    """备用：解析 get.php?is_next=true 的 JSONP 响应拿 bg/fullbg，复用 gen_wc 还原+差分。"""
    deadline = time.time() + timeout
    while not slide_resps and time.time() < deadline:
        page.wait_for_timeout(200)
    if not slide_resps:
        log("[*] 未捕获到 get.php(is_next) 响应")
        return None
    resp = slide_resps[-1]
    try:
        text = resp.text()
    except Exception as e:
        log("[*] 读取 get.php 响应失败:", e)
        return None
    m = re.search(r"geetest_\d+\((.*)\)\s*$", text, re.S) or re.search(r"\((.*)\)\s*$", text, re.S)
    if not m:
        return None
    d = json.loads(m.group(1))
    if "bg" not in d:
        d = d.get("data", d)
    static = (d.get("static_servers") or ["static.geetest.com/"])[0]
    if not static.startswith("http"):
        static = "https://" + static.lstrip("/")

    def fetch_img(path):
        url = static.rstrip("/") + "/" + path.lstrip("/")
        r = ctx.request.get(url)
        return Image.open(io.BytesIO(r.body()))

    bg = fetch_img(d["bg"])
    fbg = fetch_img(d["fullbg"])
    bg_r, fbg_r = unscramble(bg), unscramble(fbg)
    gap_x = find_gap_x(bg_r, fbg_r)
    if not (0 < gap_x < bg_r.width):
        return None

    scale = 1.0
    try:
        info = fr.evaluate(
            """() => {
            const c = document.querySelector('.canvas_bg');
            if (c) { const r = c.getBoundingClientRect(); return { rw: r.width, w: c.width }; }
            const w = document.querySelector('.geetest_window');
            if (w) return { rw: w.getBoundingClientRect().width, w: 260 };
            return null;
        }"""
        )
        if info and info.get("w"):
            scale = info["rw"] / info["w"]
    except Exception:
        pass
    log(f"[*] 网络图片还原: bg={d.get('bg')} scale={scale:.3f}")
    return gap_x, scale, bg_r.width


def human_drag(page, fr, gap_x, scale):
    """用 bezier_track.gen_track_bezier_human 生成的贝塞尔拟人轨迹驱动真实鼠标。"""
    btn = fr.locator(".geetest_slider_button:visible").first
    box = btn.bounding_box()
    if not box:
        raise RuntimeError("找不到滑块按钮的 bounding_box")
    start_x = box["x"] + box["width"] / 2
    start_y = box["y"] + box["height"] / 2
    dist = max(1.0, (gap_x - 5) * scale)  # k=5：拼图初始偏移（浏览器实测校准）

    track = gen_track_bezier_human(int(round(dist)))
    # 前两个点是协议外壳 [-61,-25,0] / [0,0,0]，真实浏览器从按下点开始拖动，跳过
    pts = track[2:]
    log(
        f"[*] 滑块起点=({start_x:.0f},{start_y:.0f}) 拖动距离={dist:.1f}px "
        f"贝塞尔轨迹 {len(pts)} 点 预计时长≈{pts[-1][2] - pts[0][2] if pts else 0}ms"
    )

    # 移动到手柄中心附近并按下
    page.mouse.move(start_x + random.uniform(-2, 2), start_y + random.uniform(-2, 2), steps=6)
    human_sleep(0.08, 0.25)
    page.mouse.down()
    t0 = time.time()

    # 按轨迹的时间戳节拍发送 mousemove（落后于计划就直接发，不再 sleep）
    for x, y, t in pts:
        target = t0 + t / 1000.0
        wait = target - time.time()
        if wait > 0:
            time.sleep(wait)
        page.mouse.move(start_x + x, start_y + y)

    human_sleep(0.04, 0.12)
    page.mouse.up()


def main():
    ap = argparse.ArgumentParser(description="有头浏览器自动登录雪球（自动滑块）")
    ap.add_argument("-phone", required=True)
    ap.add_argument("-password", required=True)
    ap.add_argument("--cdp", default="", help="接管真实 Chrome，如 http://127.0.0.1:9222")
    ap.add_argument("--profile", default=".xq_browser_profile", help="默认持久化 Chrome profile 目录")
    ap.add_argument("--keep-open", action="store_true", help="结束后不关闭浏览器")
    args = ap.parse_args()

    with sync_playwright() as p:
        browser = None
        if args.cdp:
            browser = p.chromium.connect_over_cdp(args.cdp)
            ctx = browser.contexts[0]
            page = ctx.pages[0] if ctx.pages else ctx.new_page()
            log(f"[*] 已接管 CDP: {args.cdp}")
        else:
            ctx = p.chromium.launch_persistent_context(
                user_data_dir=str(Path(args.profile).resolve()),
                channel="chrome",
                headless=False,
                viewport=None,
                locale="zh-CN",
                timezone_id="Asia/Shanghai",
                args=["--disable-blink-features=AutomationControlled", "--start-maximized"],
            )
            ctx.add_init_script(
                "Object.defineProperty(navigator,'webdriver',{get:()=>undefined});"
            )
            page = ctx.pages[0] if ctx.pages else ctx.new_page()
            log("[*] 已启动有头 Chrome（persistent profile）")

        login_resps = []
        slide_resps = []

        def on_response(resp):
            try:
                if "/snb/provider/login" in resp.url:
                    login_resps.append(resp)
                elif "/get.php" in resp.url and ("is_next=true" in resp.url or "slide3" in resp.url):
                    slide_resps.append(resp)
            except Exception:
                pass

        page.on("response", on_response)

        # 1. 打开登录页
        page.goto("https://xueqiu.com/", wait_until="domcontentloaded", timeout=60000)
        page.wait_for_timeout(3000)

        if page.locator("input[name=username]:visible").count() == 0:
            # 点页头的“登录”入口打开登录弹窗
            clicked = False
            cand = page.get_by_text("登录", exact=True)
            for i in range(cand.count()):
                el = cand.nth(i)
                try:
                    if el.is_visible():
                        el.click(timeout=3000)
                        clicked = True
                        break
                except Exception:
                    pass
            if not clicked:
                # 尝试直接访问登录路由
                page.goto("https://xueqiu.com/", wait_until="domcontentloaded")
            page.wait_for_timeout(1500)

        # 2. 账号密码登录 tab
        tab = page.get_by_text("账号密码登录", exact=True)
        tab.wait_for(state="visible", timeout=20000)
        tab.click()
        page.wait_for_timeout(300)

        # 3. 填手机号 + 密码
        u = page.locator("input[name=username]:visible").first
        u.wait_for(state="visible", timeout=10000)
        u.click()
        u.fill("")
        u.press_sequentially(args.phone, delay=random.randint(30, 70))
        page.wait_for_timeout(random.randint(150, 400))

        pw = page.locator("input[name=password]:visible").first
        pw.wait_for(state="visible", timeout=10000)
        pw.click()
        pw.fill("")
        pw.press_sequentially(args.password, delay=random.randint(40, 90))
        page.wait_for_timeout(random.randint(200, 500))

        # 4. 勾选“阅读并同意”
        log(f"[*] 协议勾选: {click_agree(page)}")

        # 5. 点登录按钮（div.modal__login__btn）
        btn = page.locator("div[class*='modal__login__btn']").filter(has_text="登").first
        btn.wait_for(state="visible", timeout=5000)
        btn.click()

        # 6. 等 geetest 滑块出现（若提示未勾选协议则补勾一次重试）
        fr = find_slider_frame(page, timeout=12)
        if fr is None:
            txt = ""
            try:
                txt = page.locator("body").inner_text(timeout=2000)[:300]
            except Exception:
                pass
            if "请阅读并勾选协议" in txt:
                log("[!] 提示未勾选协议，补勾后重试提交")
                click_agree(page)
                page.wait_for_timeout(200)
                btn.click()
                fr = find_slider_frame(page, timeout=12)
        if fr is None:
            page.screenshot(path="xq_browser_fail.png", full_page=True)
            raise RuntimeError("未等到极验滑块出现（已截图 xq_browser_fail.png）")

        # 7. 识别缺口 + 拖滑块
        page.wait_for_timeout(random.randint(600, 1000))
        res = read_gap_from_canvas(page, timeout=6)
        if res is None:
            res = read_gap_from_network(page, ctx, fr, slide_resps, timeout=8)
        if res is None:
            page.screenshot(path="xq_browser_fail.png", full_page=True)
            raise RuntimeError("canvas 和网络图片两种方式都未识别出缺口（截图 xq_browser_fail.png）")
        gap_x, scale, cw = res
        log(f"[*] 极验 iframe 已出现；图宽={cw} 缺口x={gap_x} scale={scale:.3f}")
        human_drag(page, fr, gap_x, scale)

        # 8. 等页面自动二次提交登录（geetest 成功后 JS 会调 submit）
        deadline = time.time() + 25
        while time.time() < deadline and not login_resps:
            page.wait_for_timeout(250)

        if not login_resps:
            page.screenshot(path="xq_browser_fail.png", full_page=True)
            raise RuntimeError("滑块后 25s 未收到登录响应（验证可能未通过，截图 xq_browser_fail.png）")

        resp = login_resps[-1]
        status = resp.status
        try:
            body = resp.text()
        except Exception as e:
            body = f"<读取响应体失败: {e}>"
        log(f"[*] 登录响应 HTTP {status}: {body[:400]}")

        j = {}
        try:
            j = json.loads(body)
        except Exception:
            pass
        if j.get("error_code") == 20091:
            log("[!] 账号触发风控二次验证(20091)，需按 redirect_url 在官方页面验证手机号/邮箱")
            log("    " + str(j.get("error_description", "")))
        elif j.get("result_code") == 0 or j.get("success"):
            log("[+] 登录请求成功，下面是当前 cookie：")
        else:
            log("[*] 业务返回：" + json.dumps(j, ensure_ascii=False)[:300])

        page.wait_for_timeout(1000)
        log(f"[*] 当前页面 URL: {page.url}")

        # 9. 打印当前域 cookie
        cookies = ctx.cookies(["https://www.xueqiu.com", "https://xueqiu.com"])
        kv = {c["name"]: c["value"] for c in cookies}
        log("[*] 当前 cookie: " + "; ".join(f"{k}={v}" for k, v in kv.items()))
        log("[*] xq_is_login =", kv.get("xq_is_login", "<missing>"))
        log("[*] 结果判断：", "已登录" if kv.get("xq_is_login") else "未登录/待风控验证")

        if not args.keep_open and not args.cdp:
            ctx.close()


if __name__ == "__main__":
    main()
