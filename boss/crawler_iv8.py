# -*- coding: utf-8 -*-
"""
BOSS直聘 纯协议采集器(iv8 补环境版)
====================================
- token 供应:37 响应 body 的 seed(name/ts) -> iv8 生成 __zp_stoken__(零浏览器)
- 请求层:requests + 登录 cookie(session.json),UA 与 iv8 environment 严格一致(Chrome124)
- 37 自愈:业务请求 37 时,响应自带新 seed -> 重新生成 token -> 原样重试(最多 2 轮)
- 限频:列表页间 4~8s / 详情间 3~6s / 关键词间 30~60s / 单次运行请求上限
- 断点续采:启动时读 jobs_all.json + detail_auto_results.json + 本脚本历史输出,encryptJobId 去重
- 停机保护:38(cookie 失效)/ 连续 37 自愈失败 / HTTP 异常

用法:
  python crawler_iv8.py                              # 全量:7 关键词列表 + 漏网详情
  python crawler_iv8.py --list-only --max-pages 2    # 只拉列表,每词最多 2 页
  python crawler_iv8.py --detail-only                # 只补详情(基于已有列表)
  python crawler_iv8.py --queries 爬虫 --max-pages 1 # 指定关键词试跑
"""
import argparse
import json
import os
import random
import sys
import time
from urllib.parse import quote

import requests
import iv8

HERE = os.path.dirname(os.path.abspath(__file__))

# ---------------- 配置 ----------------
UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"
CITY = "101280100"  # 广州
QUERIES = ["爬虫", "数据采集", "网络爬虫", "采集工程师", "数据抓取", "逆向工程师", "爬虫工程师"]
PAGE_SIZE = 15
LIST_API = "https://www.zhipin.com/wapi/zpgeek/search/joblist.json"
DETAIL_API = "https://www.zhipin.com/wapi/zpgeek/job/detail.json"
JS_URL_TMPL = "https://www.zhipin.com/web/common/security-js/{name}.js"

REQ_LIMIT = 250          # 单次运行总请求上限(风控纪律)
DETAIL_PER_PAGE = (5, 10)  # 每页列表只点开 5~10 条详情(真人不全点,2026-12-30 用户定的拟真策略)
BACKFILL_EVERY = 2       # 每 N 页触发回补:重拉最近 N 页列表(短间隔)刷新 securityId + 补齐未采详情
LIST_GAP = (20, 40)      # 正常翻页间隔(秒,随机)——配合抽样采详情,一轮 2~4 分钟
DETAIL_GAP = (8, 15)     # 详情间隔(秒,随机)
RELIST_GAP = (10, 20)    # 回补轮重拉列表的页间隔(秒,随机,刻意短:刚翻过的页快速扫一遍)
QUERY_GAP = (60, 120)    # 关键词切换间隔(秒,随机)
TOKEN_RETRY_MAX = 2      # 业务 37 允许的自愈重试轮数(超过即停机)
TOKEN_USE_LIMIT = 3      # token 主动轮换:最多用 3 次(窗口~5 次,留余量不等 37)
TOKEN_AGE_LIMIT = 120    # token 主动轮换:超过 120 秒(窗口~3 分钟,留余量)
COOL_ON_37 = 600         # 业务请求撞 37 后的长冷却(秒):异常事件,降速观察

FAIL_LOG = os.path.join(HERE, "iv8_crawl_failed.json")


LOG_FILE = os.path.join(HERE, "iv8_crawl.log")


def log(msg):
    line = f"[{time.strftime('%Y-%m-%d %H:%M:%S')}] {msg}"
    print(line, flush=True)
    try:
        with open(LOG_FILE, "a", encoding="utf-8") as f:
            f.write(line + "\n")
    except Exception:
        pass


def rand_float(a, b):
    return a + random.random() * (b - a)


def sleep_rand(gap, what=""):
    t = rand_float(*gap)
    if what:
        log(f"  zzz {t:.1f}s {what}")
    time.sleep(t)


# ---------------- token 供应商(iv8) ----------------
class TokenSupplier:
    """37 body 的 zpData{seed,name,ts} -> iv8 生成 __zp_stoken__

    seed 探测走独立「游客 session」(无登录 cookie):探测必然返回 37,
    但该 37 挂在游客/IP 维度,与登录账号隔离,业务请求永不裸奔。
    """

    def __init__(self):
        # 游客 session:仅 UA,无任何登录 cookie;直连不走系统代理(zhipin 国内站,代理是多余不稳定层)
        self.guest = requests.Session()
        self.guest.trust_env = False
        self.guest.headers.update({"user-agent": UA})
        self.js_cache = {}      # name -> js 源码(security-js 版本更换自动重新下载)
        self.gen_count = 0
        self.probe_fail = 0     # 连续探测失败计数

    def _probe_seed(self):
        """游客探测(无登录 cookie)-> 37 + seed 三件套(37 记在游客/IP 上,不碰账号)
        网络异常重试 2 次,仍失败抛 RuntimeError 由上层决定停机"""
        last_err = None
        for try_i in range(3):
            try:
                r = self.guest.post(
                    LIST_API + "?_=" + str(int(time.time() * 1000)),
                    headers={"user-agent": UA, "accept": "application/json, text/plain, */*",
                             "content-type": "application/x-www-form-urlencoded",
                             "origin": "https://www.zhipin.com",
                             "referer": "https://www.zhipin.com/web/geek/jobs"},
                    data={"scene": "1", "query": "python", "city": CITY, "experience": "", "degree": "",
                          "industry": "", "scale": "", "salary": "", "page": "1", "pageSize": "15"},
                    timeout=15,
                )
                zp = (r.json() or {}).get("zpData") or {}
                if "seed" not in zp:
                    raise RuntimeError(f"游客探测未拿到 seed: code={(r.json() or {}).get('code')}")
                return zp
            except requests.exceptions.RequestException as e:
                last_err = e
                log(f"  [probe] 探测网络异常(第{try_i+1}次): {type(e).__name__}")
                time.sleep(5)
        raise RuntimeError(f"游客探测连续网络失败: {last_err}")

    def _get_js(self, name):
        if name not in self.js_cache:
            url = JS_URL_TMPL.format(name=name)
            r = self.guest.get(url, headers={"user-agent": UA, "referer": "https://www.zhipin.com/"}, timeout=15)
            r.raise_for_status()
            self.js_cache[name] = r.text
            log(f"  [token] security-js {name} 已下载({len(r.text)} 字符)")
        return self.js_cache[name]

    def generate(self, zp_data):
        """zp_data: dict(seed, name, ts) -> token 字符串"""
        seed, name, ts = zp_data["seed"], zp_data["name"], int(zp_data["ts"])
        js_code = self._get_js(name)
        security_url = (
            f"https://www.zhipin.com/web/common/security-check.html"
            f"?seed={quote(seed)}&name={name}&ts={ts}&callbackUrl=&srcReferer"
        )
        environment = {
            "location": {
                "href": security_url,
                "origin": "https://www.zhipin.com",
                "protocol": "https:",
                "host": "www.zhipin.com",
                "hostname": "www.zhipin.com",
                "port": "",
                "pathname": "/web/common/security-check.html",
                "search": "?" + security_url.split("?", 1)[1],
                "hash": "",
            },
            "window": {"origin": "https://www.zhipin.com"},
        }
        html_page = f'<!DOCTYPE html><html><head></head><body><script src="{JS_URL_TMPL.format(name=name)}"></script></body></html>'
        t0 = time.time()
        with iv8.JSContext(environment=environment, config={"timezone": "Asia/Shanghai"}) as ctx:
            ctx.expose(
                {
                    "baseURL": security_url,
                    "html": html_page,
                    "headers": [],
                    "resources": {JS_URL_TMPL.format(name=name): js_code},
                },
                "snapshot",
            )
            ctx.eval("__iv8__.page.load(__iv8__.data.snapshot)")
            token = ctx.eval(f"encodeURIComponent((new window.ABC).z({json.dumps(seed)}, {ts}));")
        self.gen_count += 1
        log(f"  [token] #{self.gen_count} 生成({time.time()-t0:.2f}s, len={len(str(token))})")
        return str(token)


# ---------------- 协议客户端 ----------------
class ZpClient:
    def __init__(self, req_counter):
        self.sess = requests.Session()
        self.sess.trust_env = False  # zhipin 国内站直连,不走系统代理
        self.sess.headers.update({"user-agent": UA})
        data = json.load(open(os.path.join(HERE, "session.json"), encoding="utf-8"))
        self.login_cookie = data["cookie"]
        self.page_token = data["token"]
        self.zp_token = data["zp_token"]
        self.referer = data["referer"]
        self.supplier = TokenSupplier()   # 游客 session,37 与账号隔离
        self.token = None
        self.token_used = 0
        self.token_born = 0.0
        self.req_counter = req_counter
        self.stats = {"total": 0, "ok": 0, "code37": 0, "code17": 0, "code38": 0,
                      "token_gen": 0, "token_rotate": 0}

    def _apply_login(self):
        self.sess.cookies.clear()
        for part in self.login_cookie.split(";"):
            if "=" in part:
                k, v = part.strip().split("=", 1)
                self.sess.cookies.set(k, v, domain=".zhipin.com")

    def _set_token(self, token):
        self.token = token
        self.token_used = 0
        self.token_born = time.time()
        self._apply_login()
        self.sess.cookies.set("__zp_stoken__", token, domain=".zhipin.com")

    def start(self):
        """首 token 走游客探测(37 挂游客/IP,不碰账号)"""
        self._set_token(self.supplier.generate(self.supplier._probe_seed()))
        self.stats["token_gen"] = self.supplier.gen_count

    def _rotate(self):
        """主动轮换:用满 TOKEN_USE_LIMIT 次或超 TOKEN_AGE_LIMIT 秒 -> 游客探测拿新 seed
        探测失败时降级:沿用旧 token 发本次请求(记日志),连续 3 次轮换失败才停机"""
        if (self.token_used >= TOKEN_USE_LIMIT or time.time() - self.token_born > TOKEN_AGE_LIMIT):
            try:
                self._set_token(self.supplier.generate(self.supplier._probe_seed()))
                self.stats["token_gen"] = self.supplier.gen_count
                self.stats["token_rotate"] += 1
            except RuntimeError as e:
                self.supplier.probe_fail += 1
                if self.supplier.probe_fail >= 3:
                    raise RuntimeError(f"token 轮换连续失败 {self.supplier.probe_fail} 次: {e}")
                log(f"  [token] 轮换探测失败({self.supplier.probe_fail}/3),本次沿用旧 token: {e}")
                self.token_used = 0  # 重置计数,延缓下一次轮换尝试
                self.token_born = time.time()

    def _common_headers(self):
        return {
            "accept": "application/json, text/plain, */*",
            "origin": "https://www.zhipin.com",
            "referer": self.referer,
            "x-requested-with": "XMLHttpRequest",
            "token": self.page_token,
            "zp_token": self.zp_token,
            "traceid": "F-" + "".join(random.choice("0123456789abcdefghijklmnopqrstuvwxyz") for _ in range(24)),
        }

    def _request(self, method, url, **kw):
        """请求前主动轮换 token(不等 37);37 视为异常事件:就地自愈 + 长冷却 + 计数停机"""
        for attempt in range(TOKEN_RETRY_MAX + 1):
            self._rotate()  # 主动轮换在请求前:业务会话尽量永不撞 37
            self.req_counter.n += 1
            if self.req_counter.n > REQ_LIMIT:
                raise RuntimeError(f"请求上限 {REQ_LIMIT} 触达(风控纪律),停机")
            # 网络异常:单次重试(共 2 次),连续失败视为网络故障停机
            r = None
            for net_try in range(2):
                try:
                    r = self.sess.request(method, url, timeout=15, **kw)
                    break
                except requests.exceptions.RequestException as e:
                    log(f"  [net] 网络异常(第{net_try+1}次): {type(e).__name__}: {e}")
                    if net_try == 1:
                        raise RuntimeError(f"连续网络异常,停机落盘: {e}")
                    time.sleep(5)
            self.stats["total"] += 1
            try:
                j = r.json()
            except Exception:
                raise RuntimeError(f"HTTP {r.status_code} 非 JSON 响应,停机")
            code = j.get("code")
            if code == 0:
                self.stats["ok"] += 1
                self.token_used += 1
                return j
            if code == 37:
                self.stats["code37"] += 1
                zp = j.get("zpData") or {}
                if attempt >= TOKEN_RETRY_MAX:
                    raise RuntimeError(f"业务 37 连续 {TOKEN_RETRY_MAX+1} 次(自愈无效):环境/账号疑似被标记,停机")
                if "seed" in zp:
                    log(f"  [37] 异常事件 #{self.stats['code37']}:就地用响应 seed 换 token + 冷却 {COOL_ON_37}s")
                    self._set_token(self.supplier.generate(zp))
                    self.stats["token_gen"] = self.supplier.gen_count
                else:
                    log(f"  [37] 异常事件 #{self.stats['code37']}:响应无 seed,游客探测换 token + 冷却 {COOL_ON_37}s")
                    self._set_token(self.supplier.generate(self.supplier._probe_seed()))
                    self.stats["token_gen"] = self.supplier.gen_count
                time.sleep(COOL_ON_37)  # 异常事件:长冷却降速观察
                continue
            if code == 38:
                self.stats["code38"] += 1
                raise RuntimeError("38 登录凭证失效(需重新登录导出 session.json),停机")
            # 其他 code(17 等):业务级失败,原样返回给调用方处理
            key = "code17" if code == 17 else "other"
            self.stats[key] = self.stats.get(key, 0) + 1
            return j
        raise RuntimeError(f"37 自愈 {TOKEN_RETRY_MAX} 轮仍失败,停机(检查环境/账号)")


# ---------------- 采集编排 ----------------
class Counter:
    n = 0


def load_existing_jobs():
    """已有职位(全局去重):jobs_all.json + 本脚本输出"""
    jobs, seen = [], set()
    for fn in ["jobs_all.json", "iv8_crawl_jobs.json"]:
        p = os.path.join(HERE, fn)
        if os.path.exists(p):
            for j in json.load(open(p, encoding="utf-8")):
                if j.get("encryptJobId") and j["encryptJobId"] not in seen:
                    seen.add(j["encryptJobId"])
                    jobs.append(j)
    return jobs, seen


def load_existing_details():
    done, failed = [], []
    # auto_crawl 的分批文件 + 汇总文件 + 本脚本输出
    import glob
    paths = (
        glob.glob(os.path.join(HERE, "det_*.json"))
        + glob.glob(os.path.join(HERE, "batch_detail*.json"))
        + [os.path.join(HERE, "detail_auto_results.json")]
    )
    for p in paths:
        if not os.path.exists(p):
            continue
        try:
            x = json.load(open(p, encoding="utf-8"))
            for d in (x.get("details") if isinstance(x, dict) else x) or []:
                if isinstance(d, dict) and d.get("encryptJobId"):
                    done.append(d["encryptJobId"])
        except Exception:
            pass
    p = os.path.join(HERE, "iv8_crawl_details.json")
    if os.path.exists(p):
        for d in json.load(open(p, encoding="utf-8")):
            if d.get("encryptJobId"):
                done.append(d["encryptJobId"])
    p = os.path.join(HERE, "detail_failed.json")
    if os.path.exists(p):
        failed = json.load(open(p, encoding="utf-8"))
    return set(done), set(failed)


def save_json(path, data):
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=1)
    os.replace(tmp, path)


def init_detail_state():
    """详情断点状态(交错模式与兜底模式共享):done/failed 集合 + details 列表 + 统计"""
    done, failed_set = load_existing_details()
    details = []
    p = os.path.join(HERE, "iv8_crawl_details.json")
    if os.path.exists(p):
        details = json.load(open(p, encoding="utf-8"))
    return {
        "done": done, "failed": failed_set, "details": details,
        "failed_list": sorted(failed_set), "ok": 0, "err": 0, "dirty": 0,
    }


def _persist_details(state):
    save_json(os.path.join(HERE, "iv8_crawl_details.json"), state["details"])
    save_json(FAIL_LOG, state["failed_list"])
    state["dirty"] = 0


def _fetch_detail(client, t):
    """单条详情请求:返回 (detail_dict|None, code)"""
    url = (DETAIL_API + "?securityId=" + quote(t["securityId"]) +
           "&lid=" + quote((t.get("listLid") or t.get("lid") or "7FgQobL6jfc") + ".search." + str(t.get("itemId") or 1)) +
           "&_=" + str(int(time.time() * 1000)))
    j = client._request("GET", url, headers=client._common_headers())
    code = j.get("code")
    if code != 0:
        return None, code
    zd = j.get("zpData") or {}
    ji, bc, boss = zd.get("jobInfo") or {}, zd.get("brandComInfo") or {}, zd.get("bossInfo") or {}
    return {
        "encryptJobId": t["encryptJobId"],
        "jd": ji.get("postDescription") or "", "address": ji.get("address") or "",
        "lon": ji.get("longitude"), "lat": ji.get("latitude"),
        "showSkills": ji.get("showSkills") or [],
        "recruitmentCountDesc": ji.get("recruitmentCountDesc") or "",
        "brandName": bc.get("brandName") or "", "scaleName": bc.get("scaleName") or "",
        "stageName": bc.get("stageName") or "", "industryName": bc.get("industryName") or "",
        "bossName": boss.get("name") or "", "bossTitle": boss.get("title") or "",
    }, 0


def _crawl_details_batch(client, targets, state, args, quiet=False):
    """对 targets 逐条采详情(交错模式的页内调用 / 兜底模式的批量调用共用)"""
    for i, t in enumerate(targets):
        if args.deadline and time.time() > args.deadline:
            log(f"  时长上限:详情优雅停止(剩余条目下次续采)")
            return False
        try:
            det, code = _fetch_detail(client, t)
        except RuntimeError as e:
            log(f"  详情停机: {e}")
            return False
        if code == 0:
            state["details"].append(det)
            state["done"].add(t["encryptJobId"])
            state["ok"] += 1
        elif code == 36:
            raise RuntimeError("详情请求也 36:账号风控标记,整体停机(需人工过验证)")
        else:
            state["failed_list"].append(t["encryptJobId"])
            state["failed"].add(t["encryptJobId"])
            state["err"] += 1
            if code != 17:
                log(f"  意外 code={code} {t.get('jobName', '')}")
        state["dirty"] += 1
        if state["dirty"] >= 5:
            _persist_details(state)
        if not quiet and (i + 1) % 5 == 0:
            log(f"  详情进度 {i+1}/{len(targets)}(ok={state['ok']} err={state['err']})")
        sleep_rand(DETAIL_GAP, "")
    _persist_details(state)
    return True


def _request_list_page(client, query, page):
    """单页列表请求,返回响应 JSON(36/17 由调用方决定策略)"""
    return client._request(
        "POST", LIST_API + "?_=" + str(int(time.time() * 1000)),
        headers={**client._common_headers(), "content-type": "application/x-www-form-urlencoded"},
        data={"page": str(page), "pageSize": str(PAGE_SIZE), "city": CITY, "query": query,
              "expectInfo": "", "multiSubway": "", "multiBusinessDistrict": "", "position": "",
              "jobType": "", "salary": "", "experience": "", "degree": "", "industry": "",
              "scale": "", "stage": "", "scene": "1", "encryptExpectId": ""},
    )


def _ingest_page(zd, job_list, query, jobs, seen, rec_index, new_jobs):
    """把一页 jobList 合入 jobs:新职位入库,旧职位(重拉)刷新 securityId/itemId/listLid
    返回 (page_recs 本页全部职位引用, fresh 新增数)"""
    page_recs = []
    fresh = 0
    for jb in job_list:
        eid = jb.get("encryptJobId")
        if not eid:
            continue
        rec = rec_index.get(eid)
        if rec is None:
            rec = {k: jb.get(k) for k in [
                "securityId", "itemId", "encryptJobId", "lid", "jobName", "salaryDesc",
                "jobLabels", "jobExperience", "jobDegree", "skills", "cityName",
                "areaDistrict", "businessDistrict", "brandName", "brandScaleName",
                "brandStageName", "brandIndustry", "welfareList", "bossName", "bossTitle",
                "encryptBrandId", "gps"]}
            rec["query"] = query
            rec["crawlAt"] = time.strftime("%Y-%m-%d %H:%M:%S")
            rec["listLid"] = zd.get("lid")
            rec_index[eid] = rec
            seen.add(eid)
            jobs.append(rec)
            new_jobs.append(rec)
            fresh += 1
        else:
            # 重拉:刷新时效字段(securityId 10 分钟~1 小时时效,详情必须用新的)
            rec["securityId"] = jb.get("securityId") or rec.get("securityId")
            rec["itemId"] = jb.get("itemId") or rec.get("itemId")
            rec["listLid"] = zd.get("lid") or rec.get("listLid")
            rec["refreshAt"] = time.strftime("%Y-%m-%d %H:%M:%S")
        page_recs.append(rec)
    return page_recs, fresh


def _pending_details(state, recs):
    """recs 里还没采到详情(也未失败)的职位"""
    return [r for r in recs
            if r.get("securityId")
            and r["encryptJobId"] not in state["done"]
            and r["encryptJobId"] not in state["failed"]]


def _backfill(client, query, pages, pages_data, state, args, jobs, seen, rec_index, new_jobs):
    """回补轮(拟真真人回头重看搜索结果):
    重拉最近 N 页列表(短间隔)刷新 securityId -> 补齐这几页所有未采详情"""
    log(f"  [回看] 重拉 page {pages} 刷新 securityId(短间隔快速扫)...")
    for p in pages:
        if args.deadline and time.time() > args.deadline:
            log("  时长上限:回补中止")
            return
        j = _request_list_page(client, query, p)
        if j.get("code") == 36:
            raise RuntimeError("回补重拉也 36:账号风控标记,整体停机(需人工过验证)")
        if j.get("code") == 17:
            log(f"  [回看] page {p} 17 跳过")
            continue
        zd = j.get("zpData") or {}
        page_recs, fresh = _ingest_page(zd, zd.get("jobList") or [], query, jobs, seen, rec_index, new_jobs)
        pages_data.setdefault(p, [])
        for r in page_recs:
            if r not in pages_data[p]:
                pages_data[p].append(r)
        save_json(os.path.join(HERE, "iv8_crawl_jobs.json"), jobs)
        sleep_rand(RELIST_GAP, "")
    todo = _pending_details(state, [r for p in pages for r in pages_data.get(p, [])])
    if todo:
        log(f"  [补齐] {len(todo)} 条(前 {BACKFILL_EVERY} 页未点开的全部补齐)")
        _crawl_details_batch(client, todo, state, args, quiet=True)
    else:
        log("  [补齐] 无遗漏,继续前进")


def crawl_list(client, jobs, seen, args, state=None):
    """列表采集(拟真人浏览,2026-12-30 用户定的策略):
    翻一页 -> 只点开 5~10 条详情 -> 翻下一页
    每 BACKFILL_EVERY 页:回头重拉这几页(短间隔)刷新 securityId,把没点过的全部补齐"""
    new_jobs = []
    empty_streak = 0  # 连续空页(0 条且 resCount None)计数 = 搜索软限流信号
    interleave = state is not None
    rec_index = {r["encryptJobId"]: r for r in jobs if r.get("encryptJobId")}
    for qi, query in enumerate(args.queries):
        if args.deadline and time.time() > args.deadline:
            log(f"时长上限({args.max_minutes}min)到达,列表优雅停止")
            return new_jobs
        log(f"== 关键词[{qi+1}/{len(args.queries)}] {query} ==")
        pages_data = {}
        for page in range(1, args.max_pages + 1):
            if args.deadline and time.time() > args.deadline:
                log(f"时长上限({args.max_minutes}min)到达,列表优雅停止")
                return new_jobs
            if empty_streak >= 3:
                log(f"连续 {empty_streak} 页空响应(resCount=None):疑似搜索软限流,停止列表转详情(冷却后重跑可续采)")
                return new_jobs
            j = _request_list_page(client, query, page)
            if j.get("code") == 17:
                log(f"  page {page}: 17(列表参数失效)跳过")
                break
            if j.get("code") == 36:
                raise RuntimeError("36(账号风控标记):立即停止;人工过验证(verify_manual.js/浏览器)后重跑同命令续采")
            zd = j.get("zpData") or {}
            job_list = zd.get("jobList") or []
            page_recs, fresh = _ingest_page(zd, job_list, query, jobs, seen, rec_index, new_jobs)
            pages_data[page] = page_recs
            log(f"  page {page}: {len(job_list)} 条 / 新增 {fresh}(累计 {len(jobs)},resCount={zd.get('resCount')})")
            # 软限流识别:页返回 0 条且无 resCount(正常页 resCount 恒有值)
            if not job_list and zd.get("resCount") is None:
                empty_streak += 1
            else:
                empty_streak = 0
            save_json(os.path.join(HERE, "iv8_crawl_jobs.json"), jobs)
            # ---- 拟真浏览:本页只点开 5~10 条(真人不全点) ----
            if interleave:
                candidates = _pending_details(state, page_recs)
                k = min(len(candidates), random.randint(*DETAIL_PER_PAGE))
                sample = random.sample(candidates, k) if candidates else []
                if sample:
                    log(f"  [浏览] 点开 {k}/{len(candidates)} 条详情")
                    _crawl_details_batch(client, sample, state, args, quiet=True)
                # ---- 回补:每 BACKFILL_EVERY 页,重拉最近几页(短间隔)刷新 securityId 并补齐 ----
                if page % BACKFILL_EVERY == 0:
                    _backfill(client, query, list(range(page - BACKFILL_EVERY + 1, page + 1)),
                              pages_data, state, args, jobs, seen, rec_index, new_jobs)
            if not zd.get("hasMore") or not job_list:
                break
            sleep_rand(LIST_GAP, "换页")
        if qi < len(args.queries) - 1:
            sleep_rand(QUERY_GAP, "换关键词")
    return new_jobs


def crawl_detail(client, jobs, args, state=None):
    """兜底批量详情(--detail-only / 交错模式后的补漏)"""
    if state is None:
        state = init_detail_state()
    targets = [j for j in jobs if j.get("securityId") and j["encryptJobId"] not in state["done"] and j["encryptJobId"] not in state["failed"]]
    log(f"详情待采: {len(targets)} 条(已采 {len(state['done'])},已失败 {len(state['failed'])})")
    if not targets:
        return state["ok"], state["err"]
    _crawl_details_batch(client, targets, state, args)
    return state["ok"], state["err"]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--queries", default=None, help="逗号分隔关键词,默认 7 词全量")
    ap.add_argument("--max-pages", type=int, default=15, help="每关键词最多页数")
    ap.add_argument("--list-only", action="store_true")
    ap.add_argument("--detail-only", action="store_true")
    ap.add_argument("--no-interleave", action="store_true", help="关闭交错模式(默认:翻一页列表立即采该页详情,拟真真人浏览序列)")
    ap.add_argument("--max-minutes", type=float, default=None, help="运行时长上限(分钟),到点优雅停止并落盘")
    args = ap.parse_args()
    if args.queries:
        args.queries = [q.strip() for q in args.queries.split(",") if q.strip()]
    else:
        args.queries = QUERIES
    args.deadline = (time.time() + args.max_minutes * 60) if args.max_minutes else None

    jobs, seen = load_existing_jobs()
    log(f"启动:已有职位 {len(jobs)}(去重后),关键词 {args.queries}")

    counter = Counter()
    client = ZpClient(counter)
    log("bootstrap:游客探测 -> seed -> iv8 生成首个 token ...")
    client.start()
    log(f"token 就绪(len={len(client.token)})")

    state = None if args.no_interleave else init_detail_state()
    if not args.detail_only:
        try:
            new_jobs = crawl_list(client, jobs, seen, args, state=state)
            log(f"列表完成:新增 {len(new_jobs)}(总 {len(jobs)})")
            save_json(os.path.join(HERE, "iv8_crawl_jobs.json"), jobs)
        except RuntimeError as e:
            log(f"列表停机: {e}")
    else:
        log("跳过列表(--detail-only)")

    if not args.list_only:
        try:
            ok, err = crawl_detail(client, jobs, args, state=state)
            log(f"详情完成:ok={ok} err={err}")
        except RuntimeError as e:
            log(f"详情停机: {e}")

    log(f"统计: {json.dumps(client.stats, ensure_ascii=False)}")
    log(f"产出: iv8_crawl_jobs.json / iv8_crawl_details.json(可用 export_excel.py 合并导出)")
    log(f"日志: {LOG_FILE}")


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("\n[Ctrl+C] 手动中断:数据已按周期落盘,重跑同命令自动续采", flush=True)
        log("手动中断(Ctrl+C),断点数据已落盘")
    except RuntimeError as e:
        log(f"运行终止: {e}")
        log("断点数据已落盘,排查后重跑同命令自动续采")
    except Exception as e:
        log(f"未预期异常({type(e).__name__}): {e}")
        log("断点数据已按周期落盘,重跑同命令自动续采")
