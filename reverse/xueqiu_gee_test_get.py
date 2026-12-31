# -*- coding: utf-8 -*-
"""
雪球 gee_test/get 请求复现（统一会话版）
使用 curl_cffi 模拟 Chrome 的 TLS 指纹(JA3) + HTTP/2 指纹(Akamai)；
cookie 由 xq_session 访问首页 bootstrap 得到，不再硬编码旧 cookie。
"""
import json
import sys
import time

sys.path.insert(0, ".")
sys.stdout.reconfigure(encoding="utf-8")

import xq_session

URL = "https://www.xueqiu.com/snb/provider/gee_test/get"


def main():
    sess, state = xq_session.prepare_session(fresh_home=True, force_negotiate=False)
    params = {
        "t": str(int(time.time() * 1000)),
        "type": "login_pwd",
        "telephone": "13800138000",
        "areacode": "",
        "email": "",
    }
    r = sess.get(URL, params=params, headers=xq_session.api_headers(), timeout=20)

    print("URL       :", r.url)
    print("HTTP 版本 :", r.http_version)
    print("状态码    :", r.status_code)
    print("响应头    :", json.dumps(dict(r.headers), ensure_ascii=False, indent=2))
    print("响应体    :", r.text)
    xq_session.sync_cookies(sess, state)


if __name__ == "__main__":
    main()
