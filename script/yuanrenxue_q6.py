# -*- coding: utf-8 -*-
"""
猿人学 question/6（js混淆 回溯）—— 纯协议采集脚本（已跑通，无需浏览器）

接口:
    GET https://match.yuanrenxue.cn/api/question/6?page=&m=&q=
    共 5 页，每页 10 个数字，求加和；第 5 页 UA 必须改成 "yuanrenxue"。

参数（逆向自 /match/6 页面内联脚本 + /static/new_match/question/6/delect.js）:
    window.i = ''
    let t = Date.parse(new Date());                 # 整秒毫秒时间戳
    window.o = window.o ? (window.o = 1) : window.o++;   # o 恒为 1
    d = {"page": p, "m": r(t, window.o), "q": window.i += window.o + '-' + t + "|"}

    r(t, o) -> z(pwd=t, time=o) -> encode(pwd, time)
        明文 = time + "|" + pwd = f"{o}|{t}"        （如 "1|1797559235000"）
        输出 = encodeURIComponent(base64(RSA 密文))（+ / = -> %2B %2F %3D；requests 发 query 时再被编码成 %25...）
    q = window.i 累积链：第 1 页单段 "1-t1|"，第 2 页 "1-t1|1-t2|"，…… 第 5 页 5 段。

★ 坑 1：实际加密指数是 32769 而不是公钥里的 65537
    jsbn exp（V）: r = w(指数) - 1; for (n.copyTo(i); --r >= 0;) ...
    w()（jsbn 的 nbits）被改成:
        function w(t) { if (t === 65537) { t = 60155 } else { t = 60110 } ... }
    60155(0xEAFB) 位长 16，而 65537(0x10001) 真实位长 17 -> r=15，循环只处理 15 次
    -> 实际指数 = 2^15+1 = 32769 (0x8001)，密文 = em^32769 mod N。
    （自建密钥对在真实 Chrome 验证：32769 的逆能解出 PKCS#1 明文，65537 的逆解出乱码）

★ 坑 2：环境探测 jsfuck 依赖 location
    encrypt 模块加载时的 jsfuck 用 Function("return location") 拼字符串取 canary；
    file:// 源下拼成 "unescaje"/"escaje" 抛 ReferenceError -> 被 try 吞掉 -> jsbn DB/DM/DV 未初始化
    -> bitLength() 为 NaN -> 报 "Message too long for RSA" -> z() 返回字符串 "false"。
    http/https 源下正常拼出 unescape/escape/0xdeadbeefcafe -> 一切正常。

★ 坑 3（风控的真正原因）：PKCS#1 v1.5 的 PS "随机填充" 其实是固定伪随机流
    JSEncrypt 的随机数来自由 mousemove 种子初始化的 ARC4（oe/re/ne -> Re）。
    但种子逻辑被改坏（Be 里条件 `this.count >= 256 || Ee >= Me` 永不成立，鼠标移动不写入），
    Ae 恒由固定值填满 -> 每次页面加载的填充流完全固定：
      第 1 次加密 PS = 671244ba3e825e7d...（110 字节）
      第 2 次加密 PS = 2b4a23cb39972ed3...（110 字节）
      …… 下面 PS_STREAM 为从真实 Chrome 截获的前 8 段（按加密次序）。
    服务端会校验解密后的 PKCS#1 PS 是否匹配该固定流对应次序的片段，
    用 os.urandom 随机 PS 加密的请求一律返回 {"0.0": "风控不通过，别匆忙，放慢速度"}。
    按次序用 PS_STREAM 里的 PS 构造 em，纯 requests 即可 5 页全通（2026-12-18 实测）。
    （注：每次加密消耗 110 字节非零 PS，遇到 0x00 会重试跳过，故各段之间并非流上简单相连。）

用法:
    python yuanrenxue_q6.py              # 抓 5 页并求加和（约 20 秒）
    python yuanrenxue_q6.py 1 2 3        # 只抓指定页
    YRX_COOKIE="..." python yuanrenxue_q6.py
"""
import base64
import os
import sys
import time
import urllib.parse

import requests

BASE = 'https://match.yuanrenxue.cn/api/question/6'
TOTAL_PAGES = 5
PAGE_GAP = float(os.environ.get('YRX_PAGE_GAP', '4'))     # 页间隔（实测 4~5s 可过）

# 页面公钥（delect.js: jsencrypt 模块 setPublicKey 的 SPKI PEM）
PUB_B64 = ('MIGfMA0GCSqGSIb3DQEBAQUAA4GNADCBiQKBgQDq04c6My441Gj0UFKgrqUhAUg+kQZe'
           'UeWSPlAU9fr4HBPDldAeqzx1UR99KJHuQh/zs1HOamE2dgX9z/2oXcJaqoRIA/FXys'
           'x+z2YlJkSk8XQLcQ8EBOkp//MZrixam7lCYpNOjadQBb2Ot0U/Ky+jF2p+Ie8gSZ7'
           '/u+Wnr5grywIDAQAB')
E_JS = 32769        # w() 篡改后的实际加密指数（原公钥 e=65537 -> 少处理最高位 -> 0x8001）

# JSEncrypt 固定伪随机流产生的 PKCS#1 v1.5 填充 PS（按页面加载后的加密次序，110 字节/段）
PS_STREAM = [
    '671244ba3e825e7dca6c42867a18a2351545b95493e5a39cf42cf211687dc89e1dcd8a7b390aa3e4484a58c3a092500871a0058b4f4bc09e62bb2d98348b1922fc30cba57a41c5b99f6d0775cca89e5f9627324d2b4597ebccf0a37f1ac76d926e57671e068a3a5d37a3418918de',
    '2b4a23cb39972ed385da387bd39034ef1b6c98465cc8d25be6bea6f46306946bcf7eee598e6a49737a5dfcd82b14923616863037d8198a2d5c080de91cdac9bcde033f0e4d08fe8784516515592ce5c43ff5109badcbdb5c9533db087f58e1ef35c5bb06494cbd4cae60d8b85712',
    '09bf3093c01f9567a191ca1277a2ff0775d179f8c115cabb8d7726262fba216258ea15413050ce479ebeeb614239d221c705b2d829626788404fded245ca53c45411e72746e255d33fa83f3b629dd1973f4702474d64ac7451e4c363fb894f0d99558332ccaf9921368908eb40e7',
    'b0028a9a19981016e143753847e8a6eea8ee6db4d7d0d8605a567a86f23819e207439534e90cc9cb6911b5dbe91724d48ee560f3cdc8d06798b2b9337b9e620c9e7daed7a12d39e76d58d572c58f1f10ed92e7212bfa3192b6ab22f64e6ffa1509980133449bac0e14a93972b56f',
    '27303e58bb89a83b7a7f644c50c56277ebbf90c65f4aa74ec85c570ef3a1d46526f10b37f9ed7ae1d6af2c2a387d36c347e95606e6448f1d1ab3368b9d0cf35c72cbba90e1f7eded1477eaaa041146e61d0ae7e0081b591e089f71921c8936df40ede74ef4f762947315148e9998',
    '2fb28763951cccdec60e8ab2c9eca0dc27a07441fe22dfb0d8e624e478987e6466fe57cc8239d42a8247a2a91964573d1617e640de108732d3ef8a8e2a32c06db39dea80a0250c3a33b63698ce854ada50c85c50a37da0b9366088198ec7b9821e3270cf7b3ca3ca884084d1bb67',
    '7626c725efc77861879396c9d87542ec243ebb3be3ac56f6198e6f493baa02517174ea66e130c5d32e91d981ed7189de1c81efcd0849d5fcc55cbd8f4b8f13174d6e857e9f29728adb81fe0d658f03304854bd8a439764098d8b1e3a16eb59590afbc7bcab5526920959a40ff2bc',
    '2012ddc71767140e7eb895bf82e770dbcb2e803d703bdd20ed2503eba49dd466c68babdc80c5f5ef578e4c639c6348a56f8b870fb7028a2fe6427d7042326646885fafe9fe8cd239281f8fa547f646d06605c1cd1cfeaf8428174d87581a429e7851e344966dfdab644a564430b3',
]

SESSIONID = 'yzeq23pri62o605q4v2d9sk8b6n76rb1'
COOKIE = ('Hm_lvt_434c501fe98c1a8ec74b813751d4e3e3=1796635391; '
          f'sessionid={SESSIONID}; '
          'Hm_lvt_f80b2b389f44bbfb3bfe1704817d44e0=1796691304,1796954701,1797391176,1797556153; '
          'HMACCOUNT=E881707DA9D81FF3; '
          'Hm_lpvt_f80b2b389f44bbfb3bfe1704817d44e0=1797558792')
COOKIE = os.environ.get('YRX_COOKIE', COOKIE)

UA_PC = ('Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 '
         '(KHTML, like Gecko) Chrome/159.0.0.0 Safari/537.36')
UA_LAST_PAGE = 'yuanrenxue'          # 第 5 页要求的 UA

HEADERS = {
    'accept': 'application/json, text/javascript, */*; q=0.01',
    'accept-language': 'zh-CN,zh;q=0.9',
    'priority': 'u=1, i',
    'referer': 'https://match.yuanrenxue.cn/match/6',
    'sec-ch-ua': '"Chromium";v="158", "Not.A/Brand";v="24", "Google Chrome";v="158"',
    'sec-ch-ua-mobile': '?0',
    'sec-ch-ua-platform': '"Windows"',
    'sec-fetch-dest': 'empty',
    'sec-fetch-mode': 'cors',
    'sec-fetch-site': 'same-origin',
    'user-agent': UA_PC,
    'x-requested-with': 'XMLHttpRequest',
    'cookie': COOKIE,
}


def _tlv(b, o):
    l = b[o + 1]
    o += 2
    if l & 0x80:
        n = l & 0x7f
        l = int.from_bytes(b[o:o + n], 'big')
        o += n
    return b[o:o + l], o + l


def _load_pub(pub_b64):
    der = base64.b64decode(pub_b64)
    seq, _ = _tlv(der, 0)
    _, o = _tlv(seq, 0)          # AlgorithmIdentifier
    bit, _ = _tlv(seq, o)        # BIT STRING
    rsa_seq, _ = _tlv(bit[1:], 0)
    nb, o = _tlv(rsa_seq, 0)
    eb, _ = _tlv(rsa_seq, o)
    return int.from_bytes(nb, 'big'), int.from_bytes(eb, 'big')


N, E_RAW = _load_pub(PUB_B64)     # 1024 bit, E_RAW = 65537


def make_m(t_ms, ps_hex, o=1):
    """r(t, o) -> encodeURIComponent(base64(RSA(em))) ; em = 00 02 | PS | 00 | 'o|t'"""
    msg = f'{o}|{t_ms}'.encode('utf-8')
    em = b'\x00\x02' + bytes.fromhex(ps_hex) + b'\x00' + msg
    assert len(em) == 128, len(em)
    h = format(pow(int.from_bytes(em, 'big'), E_JS, N), 'x')
    if len(h) & 1:
        h = '0' + h
    return urllib.parse.quote(base64.b64encode(bytes.fromhex(h)).decode(), safe='')


def is_numeric(arr):
    return isinstance(arr, list) and len(arr) > 0 and not isinstance(arr[0], str)


def main():
    args = [int(x) for x in sys.argv[1:]]
    pages = args or list(range(1, TOTAL_PAGES + 1))

    s = requests.Session()
    s.headers.update(HEADERS)

    chain = []          # window.i 累积链的时间戳
    all_nums = []
    for i, p in enumerate(pages):
        t = int(time.time()) * 1000
        m = make_m(t, PS_STREAM[i], 1)
        chain.append(t)
        q = ''.join(f'1-{x}|' for x in chain)
        hdr = {'user-agent': UA_LAST_PAGE} if p == TOTAL_PAGES else {}
        r = s.get(BASE, params={'page': p, 'm': m, 'q': q}, headers=hdr, timeout=20)
        try:
            j = r.json()
        except ValueError:
            print(f'[page {p}] 非 JSON 响应 {r.status_code}: {r.text[:200]}', flush=True)
            sys.exit(1)
        data = j.get('data')
        if not is_numeric(data):
            print(f'[page {p}] 未通过: {j} (t={t})', flush=True)
            sys.exit(1)
        print(f'[page {p}] t={t} 数据: {data}', flush=True)
        all_nums.extend(data)
        if i + 1 < len(pages):
            time.sleep(PAGE_GAP)

    print('全部数字:', all_nums)
    print('加和 =', sum(all_nums))


if __name__ == '__main__':
    main()
