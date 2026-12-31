# -*- coding: utf-8 -*-
"""合龙：统一会话 → w-C 三件套 → encryptData → POST /snb/provider/login → 解密响应
用法：python xq_login.py -phone 13800138000 -password '你的密码'

统一会话（xq_session.py）：
- 启动时访问雪球首页拿当前会话 cookie（不再硬编码旧 XQ_COOKIE）
- 复用 xq_device.json 里的 device_id(client_id) / secret / fp_device_id(cookie device_id) / cookies
- 极验、登录全程共用同一个 curl_cffi Session
"""
import argparse
import json
import random
import sys
import time

sys.path.insert(0, ".")
sys.stdout.reconfigure(encoding="utf-8")

from xq_crypto import DEFAULT_KEY, sm4_decrypt, sm4_encrypt
import xq_session


def main():
    ap = argparse.ArgumentParser(description="雪球登录纯协议合龙（统一会话版）")
    ap.add_argument("-phone", required=True, help="手机号")
    ap.add_argument("-password", required=True, help="密码")
    args = ap.parse_args()

    # [0] 统一会话：bootstrap 首页 cookie + 复用/协商 device_id & secret
    sess, dev = xq_session.prepare_session(fresh_home=True, force_negotiate=False)
    device_id = dev["device_id"]           # ECDH client_id → ee2eDid
    secret = dev["secret"]                 # 协商密钥
    fp_device_id = dev.get("fp_device_id")  # 指纹 cookie device_id → sid
    print(f"[0] device_id={device_id[:24]}... secret={secret} fp_device_id={fp_device_id}")

    # [1] 极验全链路（同一个 Session）
    print("[1] 跑极验全链路（w-A/B/C，可能多轮重试）...")
    import wc_try
    res = None
    for i in range(8):
        try:
            r = wc_try.main(phone=args.phone, sess=sess, state=dev)
            if r:
                res = r
                break
        except Exception as ex:
            print(f"  第{i+1}轮异常: {ex}")
        if i < 7:
            time.sleep(random.uniform(0.8, 2.0))  # 轮间随机延时，降低风控概率
        xq_session.sync_cookies(sess, dev)
    if not res:
        print("极验未通过，退出")
        return

    # [2] 登录明文（对齐浏览器 main.js / home.js：
    #     sid = cookie device_id 指纹；ee2eDid = localStorage DEVICE_INFO.device_id(ECDH client_id)）
    form = {
        "remember_me": True,
        "xq_geetest": res["xq_geetest"],
        "username": args.phone,
        "password": args.password,
        "geetest_challenge": res["challenge"],
        "geetest_validate": res["validate"],
        "geetest_seccode": res["seccode"],
        "sid": fp_device_id,
        "secret": secret,
        "ee2eDid": device_id,
    }
    plaintext = json.dumps(form, ensure_ascii=False, separators=(",", ":"))
    print(f"[2] 明文 {len(plaintext)} 字符")
    encrypt_data = sm4_encrypt(plaintext, DEFAULT_KEY)
    print(f"[3] encryptData {len(encrypt_data)} hex")

    # [4] 用同一个 Session 提交登录
    r = sess.post("https://www.xueqiu.com/snb/provider/login",
                  json={"encryptData": encrypt_data},
                  headers=xq_session.api_headers(), timeout=20)
    if r.status_code != 200 or "forbidden" in r.text[:200].lower():
        # 兜底 form 编码
        r = sess.post("https://www.xueqiu.com/snb/provider/login",
                      data={"encryptData": encrypt_data},
                      headers=xq_session.api_headers(), timeout=20)

    xq_session.sync_cookies(sess, dev)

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
        if j.get("error_code") is not None:
            print(f"    error_code={j.get('error_code')} error_description={j.get('error_description', '')[:120]}")
        print(f"    result_code={j.get('result_code')} message={str(j.get('message', ''))[:80]}")
        data = j.get("data")
        if data:
            dec = sm4_decrypt(data, secret)
            print(f"[5] ★★★ 响应解密成功（secret 正确 + encryptData 被接受）:\n{dec[:400]}")
        elif j.get("error_code") == 0 or j.get("result_code") == 0:
            print("[5] ★★★ 登录成功！")
        elif j.get("error_code") == 20091:
            print("[5] [!] 触发风控二次验证(20091)，redirect_url:",
                  j.get("redirect_url"))
        else:
            print(f"[5] 无加密 data 字段，完整响应: {r.text[:300]}")
    except Exception as ex:
        print("    非JSON响应:", r.text[:200], ex)


if __name__ == "__main__":
    main()
