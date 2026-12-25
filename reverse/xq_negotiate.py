# -*- coding: utf-8 -*-
"""雪球 ECDH 密钥协商试水：public_key 接口 → secret/device_id"""
import json
import sys

from curl_cffi import requests

sys.path.insert(0, ".")
sys.stdout.reconfigure(encoding="utf-8")
from xq_crypto import negotiate_secret, sm2_keypair

XQ_COOKIE = ("cookiesu=841791854666654; device_id=1e29a1a4bd9d0d44d92c0266f439bbb4; "
             "s=bt1667l7ez; bid=74791fb39b5392b13992e91879d98174_mviv9b13; is_overseas=0; "
             "xq_a_token=b2ec1d2f21350152eebe1beb71b543eb7520e9fc; "
             "xqat=b2ec1d2f21350152eebe1beb71b543eb7520e9fc; "
             "xq_r_token=33cf12b596af0b9c488d620ddd524f06ceb7edd6; u=841791854666654")
H = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/159.0.0.0 Safari/537.36",
     "Referer": "https://xueqiu.com/", "Cookie": XQ_COOKIE,
     "Origin": "https://xueqiu.com",
     "Accept": "application/json, text/plain, */*",
     "Accept-Language": "zh-CN,zh;q=0.9"}

pub, priv = sm2_keypair()
print(f"前端公钥: {pub[:40]}...({len(pub)} hex)")
print(f"前端私钥: {priv[:20]}...")

r = requests.get("https://www.xueqiu.com/snb/provider/public_key",
                 params={"publicKey": pub, "ee2e_did": ""},
                 headers=H, impersonate="chrome152", timeout=20)
print("状态:", r.status_code)
print("响应:", r.text[:500])

try:
    j = r.json()
    data = j.get("data") or j
    client_id, server_pub = data["client_id"], data["public_key"]
    secret = negotiate_secret(priv, server_pub)
    print(f"\ndevice_id(client_id) = {client_id}")
    print(f"服务端公钥 = {server_pub[:40]}...")
    print(f"secret = {secret}")
    json.dump({"device_id": client_id, "secret": secret},
              open("xq_device.json", "w", encoding="utf-8"))
    print("已存 xq_device.json")
except Exception as ex:
    print("解析失败:", ex)
