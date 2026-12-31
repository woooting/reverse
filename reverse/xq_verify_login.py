# -*- coding: utf-8 -*-
"""验证登录态：access_token 种成 cookie → 调需登录接口对比
用法：python xq_verify_login.py -token <access_token> -uid <uid>"""
import argparse
import sys

from curl_cffi import requests

sys.path.insert(0, ".")
sys.stdout.reconfigure(encoding="utf-8")

UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/159.0.0.0 Safari/537.36")


def probe(sess, name, url, params=None):
    try:
        r = sess.get(url, params=params, headers={
            "User-Agent": UA, "Referer": "https://xueqiu.com/",
            "Accept": "application/json, text/plain, */*"}, timeout=15)
        body = r.text[:150].replace("\n", "")
        print(f"  [{name}] {r.status_code} {body}")
        return r.status_code == 200 and '"error' not in body[:50]
    except Exception as ex:
        print(f"  [{name}] 异常: {str(ex)[:80]}")
        return False


def main():
    ap = argparse.ArgumentParser(description="验证雪球登录态")
    ap.add_argument("-token", required=True, help="access_token")
    ap.add_argument("-uid", required=True, help="uid")
    args = ap.parse_args()

    import xq_session
    state = xq_session.load_state()
    dev_id = state.get("fp_device_id", "")
    cookie = (f"xq_a_token={args.token}; xqat={args.token}; u={args.uid}; "
              + (f"device_id={dev_id}; " if dev_id else "") + "is_overseas=0")

    tests = [
        ("行情-大盘(需登录)", "https://stock.xueqiu.com/v5/stock/batch/quote.json",
         {"symbol": "SH000001,SZ399001"}),
        ("自选分组(需登录)", "https://stock.xueqiu.com/v5/stock/user/group.json", None),
        ("我的时间线(需登录)", "https://xueqiu.com/v4/statuses/user_timeline.json", None),
    ]

    print("===== 带登录 cookie =====")
    s1 = requests.Session(impersonate="chrome152")
    s1.headers.update({"Cookie": cookie})
    ok = sum(probe(s1, n, u, p) for n, u, p in tests)

    print("\n===== 不带 cookie（对照，应被拒）=====")
    s2 = requests.Session(impersonate="chrome152")
    denied = 0
    for n, u, p in tests:
        try:
            r = s2.get(u, params=p, headers={"User-Agent": UA,
                         "Referer": "https://xueqiu.com/"}, timeout=15)
            rejected = r.status_code != 200 or '"error' in r.text[:50]
            denied += rejected
            print(f"  [{n}] {r.status_code} {r.text[:100]}".replace("\n", ""))
        except Exception as ex:
            print(f"  [{n}] 异常: {str(ex)[:80]}")

    print(f"\n结论：带 cookie 通过 {ok}/{len(tests)}，无 cookie 被拒 {denied}/{len(tests)}")
    if ok == len(tests) and denied == len(tests):
        print("★ 登录态 100% 有效——纯协议登录完全成功！")


if __name__ == "__main__":
    main()
