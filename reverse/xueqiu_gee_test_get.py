# -*- coding: utf-8 -*-
"""
雪球 gee_test/get 请求复现
使用 curl_cffi 模拟 Chrome 的 TLS 指纹(JA3) + HTTP/2 指纹(Akamai)
"""
import json
from curl_cffi import requests

URL = "https://www.xueqiu.com/snb/provider/gee_test/get"
PARAMS = {
    "t": "1797560835634",
    "type": "login_pwd",
    "telephone": "13800138000",
    "areacode": "",
    "email": "",
}

COOKIE = (
    "cookiesu=841791854666654; "
    "device_id=1e29a1a4bd9d0d44d92c0266f439bbb4; "
    "smidV2=202610130924278303b15e6f66ff94f59f691ebf1bcc94001e7b5ca2bcfb540; "
    "s=bt1667l7ez; "
    "bid=74791fb39b5392b13992e91879d98174_mviv9b13; "
    "_c_WBKFRo=EEbCmO3ThRloNkhSbk2BqSSZBoHFvNWmDza1bthN; "
    "Hm_lvt_1db88642e346389874251b5a1eded6e3=1797315876,1797327631,1797476752,1797555459; "
    "HMACCOUNT=E881707DA9D81FF3; "
    "is_overseas=0; "
    "xq_a_token=b2ec1d2f21350152eebe1beb71b543eb7520e9fc; "
    "xqat=b2ec1d2f21350152eebe1beb71b543eb7520e9fc; "
    "xq_r_token=33cf12b596af0b9c488d620ddd524f06ceb7edd6; "
    "xq_id_token=eyJ0eXAiOiJKV1QiLCJhbGciOiJSUzI1NiJ9."
    "eyJ1aWQiOi0xLCJpc3MiOiJ1YyIsImV4cCI6MTc5OTE5ODg4OSwiY3RtIjoxNzk3NTYwODEzNTYyLCJjaWQiOiJkOWQwbjRBWnVwIn0."
    "TVlOAlGiDRSUHCeRuSuvxOCObktwszfhhdSqYJ99DzBbpEkRUpX4PIPaoKOjmjBjpmgaYUiWFr9w5qfnbOeA2MIfsSWcRHb9hijjTmBcwseXkaQch42E8-Fnr-xoWQ3smiwExnaLnxMmZJjcOHClJzPDGRI6aF1sxj9h932mgMCLlqvNDToI4al42JGFsu5bueHoEvI7pYgC6-9tHkEtosckx2rowj6YCnrVplBTY65G2Onc2jUl61bjMIjaMqLfil7SBdzErphnhIdtPTj6TBBADTPesuP3ChdHGBeGmIoHWP8pc1XHt1MtlBYWEuZqaRe6_0VqnQcybljUWRhxCw; "
    "u=841791854666654; "
    "Hm_lpvt_1db88642e346389874251b5a1eded6e3=1797560825; "
    ".thumbcache_f24b8bbe5a5934237bbc0eda20c1b6e7=rSJWWQMaMwlStPz0Fj6aB1ZFroOU0eJ6oyk75h0l+E03Xw3fmKnb5jGdqqAobdvhwCZ1I+xNDfTei/3TP0th0g%3D%3D"
)

HEADERS = {
    "sec-ch-ua-platform": '"Windows"',
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/159.0.0.0 Safari/537.36",
    "Accept": "application/json, text/plain, */*",
    "sec-ch-ua": '"Google Chrome";v="159", "Not/A)Brand";v="8", "Chromium";v="159"',
    "sec-ch-ua-mobile": "?0",
    "Sec-Fetch-Site": "same-origin",
    "Sec-Fetch-Mode": "cors",
    "Sec-Fetch-Dest": "empty",
    "Referer": "https://www.xueqiu.com/",
    # Accept-Encoding 由 curl_cffi 按浏览器指纹自动处理 (gzip, deflate, br, zstd)
    "Accept-Language": "zh-CN,zh;q=0.9",
    "Cookie": COOKIE,
}


def main():
    # impersonate="chrome152" 模拟 Chrome 的 TLS(JA3) 与 HTTP/2 指纹
    s = requests.Session(impersonate="chrome152")
    r = s.get(URL, params=PARAMS, headers=HEADERS, impersonate="chrome152")

    print("URL       :", r.url)
    print("HTTP 版本 :", r.http_version)
    print("状态码    :", r.status_code)
    print("响应头    :", json.dumps(dict(r.headers), ensure_ascii=False, indent=2))
    print("响应体    :", r.text)


if __name__ == "__main__":
    main()
