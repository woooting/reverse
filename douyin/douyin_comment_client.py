#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
本地生成 a_bogus 并调用抖音评论列表接口，打印真实请求/响应数据。
用法：
  python douyin_comment_client.py --aweme-id 7626226229896678656 --cursor 0 --count 5 --show-comments 5
  python douyin_comment_client.py --url "<原始评论接口 URL>" --show-comments 10
依赖：Node + douyin/sign_a_bogus.js，Python curl_cffi
"""
import argparse
import json
import os
import subprocess
import sys
from urllib.parse import urlencode, urlsplit, parse_qsl, urlunsplit

from curl_cffi import requests as creq

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
STATE_PATH = os.path.join(BASE_DIR, "douyin_login_state.json")
SIGN_JS = os.path.join(BASE_DIR, "sign_a_bogus.js")

try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass


def load_state():
    with open(STATE_PATH, "r", encoding="utf-8") as f:
        return json.load(f)


def build_comment_url(aweme_id, cursor, count, state):
    cookies = state.get("cookies", {})
    uifid = cookies.get("UIFID", "")
    verify_fp = cookies.get("s_v_web_id", "")
    params = [
        ("device_platform", "webapp"),
        ("aid", "6383"),
        ("channel", "channel_pc_web"),
        ("aweme_id", aweme_id),
        ("cursor", str(cursor)),
        ("count", str(count)),
        ("item_type", "0"),
        ("whale_cut_token", ""),
        ("cut_version", "1"),
        ("rcFT", ""),
        ("update_version_code", "170400"),
        ("pc_client_type", "1"),
        ("pc_libra_divert", "Windows"),
        ("support_h265", "1"),
        ("support_dash", "1"),
        ("cpu_core_num", "20"),
        ("version_code", "170400"),
        ("version_name", "17.4.0"),
        ("cookie_enabled", "true"),
        ("screen_width", "1707"),
        ("screen_height", "1067"),
        ("browser_language", "zh-CN"),
        ("browser_platform", "Win32"),
        ("browser_name", "Chrome"),
        ("browser_version", "159.0.0.0"),
        ("browser_online", "true"),
        ("engine_name", "Blink"),
        ("engine_version", "159.0.0.0"),
        ("os_name", "Windows"),
        ("os_version", "10"),
        ("device_memory", "16"),
        ("platform", "PC"),
        ("downlink", "10"),
        ("effective_type", "4g"),
        ("round_trip_time", "50"),
        ("webid", "7724947401610708515"),
        ("uifid", uifid),
    ]
    if verify_fp:
        params.extend([("verifyFp", verify_fp), ("fp", verify_fp)])
    return "https://www.douyin.com/aweme/v1/web/comment/list/?" + urlencode(params)


def sign_url(base_url):
    out = subprocess.check_output(["node", SIGN_JS, base_url], cwd=BASE_DIR)
    return out.decode("utf-8").strip()


def strip_signature(url):
    parts = urlsplit(url)
    q = [(k, v) for k, v in parse_qsl(parts.query, keep_blank_values=True)
         if k not in ("a_bogus", "msToken", "X-Bogus")]
    return urlunsplit((parts.scheme, parts.netloc, parts.path, urlencode(q), parts.fragment))


def fetch_comments(url, state):
    signed = sign_url(strip_signature(url))
    headers = {
        "Cookie": state["cookie_header"],
        "User-Agent": state["user_agent"],
        "Referer": "https://www.douyin.com/video/7626226229896678656",
        "Accept": "application/json, text/plain, */*",
    }
    resp = creq.get(signed, headers=headers, impersonate="chrome", timeout=20)
    resp.encoding = "utf-8"
    return resp.status_code, resp.text, signed


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--aweme-id", default="7626226229896678656")
    ap.add_argument("--cursor", type=int, default=0)
    ap.add_argument("--count", type=int, default=5)
    ap.add_argument("--url", default="")
    ap.add_argument("--print-url", action="store_true", help="打印实际发出的完整签名 URL")
    ap.add_argument("--show-comments", type=int, default=5, help="打印前 N 条评论详情")
    ap.add_argument("--save-response", default=os.path.join(BASE_DIR, "last_comment_response.json"),
                    help="原始响应 JSON 保存路径，空字符串表示不保存")
    args = ap.parse_args()

    state = load_state()
    base = args.url or build_comment_url(args.aweme_id, args.cursor, args.count, state)
    status, text, signed = fetch_comments(base, state)
    data = json.loads(text)
    comments = data.get("comments") or []

    if args.print_url:
        print("请求 URL:")
        print(signed)
        print()
    print(f"HTTP 状态: {status}")
    print(f"status_code: {data.get('status_code')}")
    print(f"返回评论数: {len(comments)}  has_more: {data.get('has_more')}  下一 cursor: {data.get('cursor')}")
    print(f"a_bogus: {dict(parse_qsl(urlsplit(signed).query)).get('a_bogus', '')}")
    print()

    for i, c in enumerate(comments[:max(0, args.show_comments)], 1):
        user = c.get("user") or {}
        text_ = (c.get("text") or "").replace("\n", " ")
        print(f"[{i}] 昵称: {user.get('nickname')}  uid: {user.get('uid')}  点赞: {c.get('digg_count')}  cid: {c.get('cid')}")
        print(f"    {text_}")
        print()

    if args.save_response:
        with open(args.save_response, "w", encoding="utf-8") as f:
            f.write(text)
        print(f"原始响应已保存: {args.save_response}")


if __name__ == "__main__":
    main()
