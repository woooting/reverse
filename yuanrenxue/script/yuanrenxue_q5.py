# -*- coding: utf-8 -*-
"""
猿人学 question/5 采集脚本（js混淆 乱码增强）

参数/签名来源（逆向自页面 + vmp.js）:
    window._$is      = new Date().valueOf().toString()   -> 请求参数 m（13位毫秒时间戳字符串）
    window.$_zw[23]  = Date.parse(new Date())             -> 请求参数 f（整秒毫秒时间戳）
    document.cookie 的 m = _0x474032(window._$is)         -> 魔改 MD5(_$is) 的 32 位 hex
        （不是原始时间戳！vmp.js 里写的是 document.cookie='m='+_0x474032(_$yw)+'; path=/'）
    document.cookie 的 RM4hZBv0dDon443M = window._$ss     -> 另一个必需的 token：
        _$pr 是一个 5 元素数组（最后一个元素 = 魔改 MD5(_$is)）；
        把它 toString() 用 AES-128-ECB/PKCS7 加密后 base64：
            key = Utf8(btoa(_$is).slice(0, 16))
        （vmp.js: CryptoJS.AES.encrypt(Utf8.parse(_$pr.toString()), _$qF,
                    {mode: ECB, padding: Pkcs7}).toString()，写入 cookie RM4hZBv0dDon443M）
    验证过的真实样本:
        _$is = 1797402086152, f = 1797402085000
        cookie m = 2a31737b37457ad1d4b301e37c05f3ea
        cookie RM4hZBv0dDon443M = 2eBmK+WNFo4...（与浏览器捕获完全一致）

魔改 MD5（从 vmp.js 的 _0x11a7a2 逐步骤抽取，与真实浏览器样本对拍通过）:
    结构同标准 MD5，仅若干加法常量 T[i] 被改:
        T[0]  = 0x7d60c
        T[25] = 0xc33755f6
        T[28] = 0xa3557185
        T[32] = 0xfdbed7d2
        T[36] = 0xa4beea44   (源码: -0x5b4115bc * b64pad, b64pad = eval.length = 1)
        T[43] = 0x2d511fd9
        T[44] = 0xfc2edfe9
        T[53] = 0x8f107612
        T[54] = 0xf9bb0ead
        T[61] = 0xbd3aee4d
        T[63] = 0xeb86d3ff
    其余常量运行时被还原为标准 MD5 值 (_$6_=-0x173848aa=T[1], _$tT=-0x275e197f=T[22],
    _$Jy=-0x182c0438=T[23])。
    验证: magic_md5('1797402086152') == '2a31737b37457ad1d4b301e37c05f3ea'

用法:
    python yuanrenxue_q5.py            # 只抓第 1 页
    python yuanrenxue_q5.py 1 2 3 4 5  # 抓多页
"""
import base64
import math
import struct
import sys
import time

import requests
from cryptography.hazmat.primitives import padding as sympad
from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes

BASE = 'https://match.yuanrenxue.cn/api/question/5'
SESSIONID = 'yzeq23pri62o605q4v2d9sk8b6n76rb1'

UA_BROWSER = ('Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 '
              '(KHTML, like Gecko) Chrome/158.0.0.0 Safari/537.36')

HEADERS = {
    'accept': 'application/json, text/javascript, */*; q=0.01',
    'accept-language': 'zh-CN,zh;q=0.9',
    'priority': 'u=1, i',
    'referer': 'https://match.yuanrenxue.cn/match/5',
    'sec-ch-ua': '"Chromium";v="158", "Not.A/Brand";v="24", "Google Chrome";v="158"',
    'sec-ch-ua-mobile': '?0',
    'sec-ch-ua-platform': '"Windows"',
    'sec-fetch-dest': 'empty',
    'sec-fetch-mode': 'cors',
    'sec-fetch-site': 'same-origin',
    'user-agent': UA_BROWSER,
    'x-requested-with': 'XMLHttpRequest',
}

# ---------------- 魔改 MD5 ----------------
_T = [int(abs(math.sin(i + 1)) * 4294967296) & 0xFFFFFFFF for i in range(64)]
_T_OVERRIDE = {
    0: 0x7d60c,
    25: 0xC33755F6,
    28: 0xA3557185,
    32: 0xFDBED7D2,
    36: 0xA4BEEA44,   # (-0x5b4115bc * b64pad) & 0xffffffff, b64pad = eval.length = 1
    43: 0x2D511FD9,
    44: 0xFC2EDFE9,
    53: 0x8F107612,
    54: 0xF9BB0EAD,
    61: 0xBD3AEE4D,
    63: 0xEB86D3FF,
}
for _i, _v in _T_OVERRIDE.items():
    _T[_i] = _v

_S = ([7, 12, 17, 22] * 4 + [5, 9, 14, 20] * 4 +
      [4, 11, 16, 23] * 4 + [6, 10, 15, 21] * 4)
_IDX = (list(range(16)) +
        [1, 6, 11, 0, 5, 10, 15, 4, 9, 14, 3, 8, 13, 2, 7, 12] +
        [5, 8, 11, 14, 1, 4, 7, 10, 13, 0, 3, 6, 9, 12, 15, 2] +
        [0, 7, 14, 5, 12, 3, 10, 1, 8, 15, 6, 13, 4, 11, 2, 9])


def _rotl(x, c):
    return ((x << c) | (x >> (32 - c))) & 0xFFFFFFFF


def magic_md5(msg):
    """与 vmp.js 中 _0x474032(str) 等价的魔改 MD5（输入按 UTF-8）"""
    data = msg.encode('utf-8')
    ml = len(data) * 8
    data += b'\x80'
    while len(data) % 64 != 56:
        data += b'\x00'
    data += struct.pack('<Q', ml)

    a0, b0, c0, d0 = 0x67452301, 0xEFCDAB89, 0x98BADCFE, 0x10325476
    for cs in range(0, len(data), 64):
        M = struct.unpack('<16I', data[cs:cs + 64])
        A, B, C, D = a0, b0, c0, d0
        for i in range(64):
            # 经典 md5.js 轮换: 更新 A, D, C, B 轮流, 每步的三个参数也顺移
            t = i % 4
            if t == 0:
                x, y, z, cur = B, C, D, A
            elif t == 1:
                x, y, z, cur = A, B, C, D
            elif t == 2:
                x, y, z, cur = D, A, B, C
            else:
                x, y, z, cur = C, D, A, B
            if i < 16:
                f = (x & y) | ((~x & 0xFFFFFFFF) & z)
            elif i < 32:
                f = (x & z) | (y & (~z & 0xFFFFFFFF))
            elif i < 48:
                f = x ^ y ^ z
            else:
                f = y ^ (x | (~z & 0xFFFFFFFF))
            tmp = (cur + (f & 0xFFFFFFFF) + M[_IDX[i]] + _T[i]) & 0xFFFFFFFF
            new = (x + _rotl(tmp, _S[i])) & 0xFFFFFFFF
            if t == 0:
                A = new
            elif t == 1:
                D = new
            elif t == 2:
                C = new
            else:
                B = new
        a0 = (a0 + A) & 0xFFFFFFFF
        b0 = (b0 + B) & 0xFFFFFFFF
        c0 = (c0 + C) & 0xFFFFFFFF
        d0 = (d0 + D) & 0xFFFFFFFF

    return ''.join('%02x' % b for b in struct.pack('<4I', a0, b0, c0, d0))


def aes_ecb_pkcs7_b64(plaintext, key):
    """AES-128-ECB + PKCS7，返回 base64（等价 CryptoJS.AES.encrypt(...).toString()）"""
    padder = sympad.PKCS7(128).padder()
    data = padder.update(plaintext.encode('utf-8')) + padder.finalize()
    enc = Cipher(algorithms.AES(key), modes.ECB()).encryptor()
    ct = enc.update(data) + enc.finalize()
    return base64.b64encode(ct).decode()


def gen_params():
    """同一时刻生成:
        m        = window._$is       (完整毫秒时间戳字符串)
        f        = window.$_zw[23]   (整秒毫秒时间戳)
        cookie_m = 魔改 MD5(m)        (document.cookie 里的 m)
        token    = RM4hZBv0dDon443M  (document.cookie 里另一个必需的 token)
    """
    now_ms = int(time.time() * 1000)
    m = str(now_ms)
    f = (now_ms // 1000) * 1000
    cookie_m = magic_md5(m)
    # 浏览器里 _$pr 是 5 个魔改 md5 组成的数组（服务端校验：5 项且最后一项 = md5(m)）
    pr_list = [cookie_m] * 5
    key = base64.b64encode(m.encode('ascii'))[:16]   # btoa(m).slice(0, 16)
    token = aes_ecb_pkcs7_b64(','.join(pr_list), key)
    return m, f, cookie_m, token


def fetch(page=1, timeout=15):
    m, f, cookie_m, token = gen_params()
    h = dict(HEADERS)
    if page == 5:
        h['user-agent'] = 'yuanrenxue'   # 第 5 页要求 UA 改为 yuanrenxue
    params = {'page': page, 'm': m, 'f': f}
    cookies = {'sessionid': SESSIONID, 'm': cookie_m, 'RM4hZBv0dDon443M': token}
    r = requests.get(BASE, params=params, headers=h, cookies=cookies, timeout=timeout)
    return r


def main():
    pages = [int(x) for x in sys.argv[1:]] or [1]
    # 浏览器同一页面加载后 m / f / cookie m / token 固定不变，多页复用同一组
    m, f, cookie_m, token = gen_params()
    all_data = []
    for page in pages:
        h = dict(HEADERS)
        if page == 5:
            h['user-agent'] = 'yuanrenxue'   # 第 5 页要求 UA 改为 yuanrenxue
        params = {'page': page, 'm': m, 'f': f}
        cookies = {'sessionid': SESSIONID, 'm': cookie_m, 'RM4hZBv0dDon443M': token}
        r = requests.get(BASE, params=params, headers=h, cookies=cookies, timeout=15)
        print('=== page={} HTTP {} m={} f={} cookie_m={} ==='.format(page, r.status_code, m, f, cookie_m))
        try:
            js = r.json()
            print(js)
            if isinstance(js, dict) and isinstance(js.get('data'), list):
                all_data.extend(x for x in js['data'] if isinstance(x, (int, float)))
        except ValueError:
            print(r.text[:1000])
    if all_data:
        print('total numbers: {}  sum: {}'.format(len(all_data), sum(all_data)))


if __name__ == '__main__':
    main()
