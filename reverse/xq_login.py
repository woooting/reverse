# -*- coding: utf-8 -*-
"""合龙：w-C 三件套 → encryptData → POST /snb/provider/login → 解密响应
用法：python xq_login.py -phone 13800138000 -password '你的密码'"""
import argparse
import json
import sys

from curl_cffi import requests

sys.path.insert(0, ".")
sys.stdout.reconfigure(encoding="utf-8")
from xq_crypto import DEFAULT_KEY, sm4_decrypt, sm4_encrypt

XQ_COOKIE = ("cookiesu=841791854666654; device_id=1e29a1a4bd9d0d44d92c0266f439bbb4; "
             "s=bt1667l7ez; bid=74791fb39b5392b13992e91879d98174_mviv9b13; is_overseas=0; "
             "xq_a_token=b2ec1d2f21350152eebe1beb71b543eb7520e9fc; "
             "xqat=b2ec1d2f21350152eebe1beb71b543eb7520e9fc; "
             "xq_r_token=33cf12b596af0b9c488d620ddd524f06ceb7edd6; u=841791854666654")
UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/159.0.0.0 Safari/537.36")


def main():
    ap = argparse.ArgumentParser(description="雪球登录纯协议合龙")
    ap.add_argument("-phone", required=True, help="手机号")
    ap.add_argument("-password", required=True, help="密码")
    args = ap.parse_args()

    dev = json.load(open("xq_device.json", encoding="utf-8"))
    device_id, secret = dev["device_id"], dev["secret"]
    print(f"[0] device_id={device_id[:20]}... secret={secret}")

    print("[1] 跑极验全链路（w-A/B/C，可能多轮重试）...")
    import wc_try
    res = None
    for i in range(8):
        try:
            r = wc_try.main(phone=args.phone)
            if r:
                res = r
                break
        except Exception as ex:
            print(f"  第{i+1}轮异常: {ex}")
    if not res:
        print("极验未通过，退出")
        return

    # 登录明文（main.js @233200-235830 字段序）
    form = {
        "remember_me": True,
        "xq_geetest": res["xq_geetest"],
        "username": args.phone,
        "password": args.password,
        "geetest_challenge": res["challenge"],
        "geetest_validate": res["validate"],
        "geetest_seccode": res["seccode"],
        "sid": device_id,
        "secret": secret,
        "ee2eDid": device_id,
    }
    plaintext = json.dumps(form, ensure_ascii=False, separators=(",", ":"))
    print(f"[2] 明文 {len(plaintext)} 字符")
    encrypt_data = sm4_encrypt(plaintext, DEFAULT_KEY)
    print(f"[3] encryptData {len(encrypt_data)} hex")

    sess = requests.Session(impersonate="chrome152")
    H = {"User-Agent": UA, "Origin": "https://www.xueqiu.com",
         "Referer": "https://www.xueqiu.com/",
         "Accept": "application/json, text/plain, */*", "Cookie": XQ_COOKIE}
    # 先按 axios JSON 体发（y.a.post("/snb/provider/login", {encryptData})）
    r = sess.post("https://www.xueqiu.com/snb/provider/login",
                  json={"encryptData": encrypt_data}, headers=H, timeout=20)
    if r.status_code != 200 or "forbidden" in r.text[:200].lower():
        # 兜底 form 编码
        r = sess.post("https://www.xueqiu.com/snb/provider/login",
                      data={"encryptData": encrypt_data}, headers=H, timeout=20)
    print(f"[4] 登录响应: {r.status_code}")
    print("    ---- 完整响应头 ----")
    for k, v in r.headers.items():
        print(f"    {k}: {v}")
    print("    ---- session 收到的 cookie ----")
    for k, v in sess.cookies.get_dict().items():
        print(f"    {k}={v}")
    cookie_str = "; ".join(f"{k}={v}" for k, v in sess.cookies.get_dict().items())
    print("    ---- 可直接使用的 Cookie 串 ----")
    print(f"    {cookie_str}")
    try:
        j = r.json()
        print(f"    result_code={j.get('result_code')} message={j.get('message', '')[:80]}")
        data = j.get("data")
        if data:
            dec = sm4_decrypt(data, secret)
            print(f"[5] ★★★ 响应解密成功（secret 正确 + encryptData 被接受）:\n{dec[:400]}")
        elif j.get("result_code") == 0:
            print("[5] ★★★ 登录成功！")
        else:
            print(f"[5] 无加密 data 字段，完整响应: {r.text[:300]}")
    except Exception as ex:
        print("    非JSON响应:", r.text[:200], ex)


if __name__ == "__main__":
    main()
