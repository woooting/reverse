# -*- coding: utf-8 -*-
"""
猿人学 question/4 探测脚本（题4）

现象: 翻页接口返回的 JSON 中 info 字段不是正常数据。
本脚本先复刻浏览器完整请求(有序 headers + cookie)打一遍 page=2, 观察 raw 响应与 info 字段结构。
"""
import json
from collections import OrderedDict
from curl_cffi import requests as cr

BASE = 'https://match.yuanrenxue.cn/api/question/4'
UA = ('Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 '
      '(KHTML, like Gecko) Chrome/158.0.0.0 Safari/537.36')

COOKIE = ('sessionid=wu8628lv8wrd2k90mq37rzgoq6ztkbgq; '
          'Hm_lvt_434c501fe98c1a8ec74b813751d4e3e3=1796635391; '
          'Hm_lvt_f80b2b389f44bbfb3bfe1704817d44e0=1796606680,1796691304; '
          'HMACCOUNT=E881707DA9D81FF3; '
          'RM4hZBv0dDon443M=kHt8Ea+9vzWauvi8ONvFpkBsOuWcXodDt8O652WA9N7dQ6PKsGxfqbDtjqkL4nU8l'
          'MAUiUvfTu2u83+/mTqz9sjzPVgGBQltoccRP8IRbjJlDW4jyHLOFW3fq/Gp2b5e0jfRW91K0gpg4O97Cp'
          'Kvu/erlcIHL3OjHn0T59APRIK81io5i5D9p527QvistmDBQqrmi+h23oTC/QOvI+hk9I5DLHuc+teprpH'
          'rkGIghqI=; '
          'm=dc8404898b76d0506902896479f732ee|1796715370594; '
          'Hm_lpvt_f80b2b389f44bbfb3bfe1704817d44e0=1796785328')


def browser_headers():
    """按浏览器抓包顺序复刻请求头(cookie 置尾)"""
    return OrderedDict([
        ('Host', 'match.yuanrenxue.cn'),
        ('Connection', 'keep-alive'),
        ('Pragma', 'no-cache'),
        ('Cache-Control', 'no-cache'),
        ('sec-ch-ua-platform', '"Windows"'),
        ('X-Requested-With', 'XMLHttpRequest'),
        ('User-Agent', UA),
        ('Accept', 'application/json, text/javascript, */*; q=0.01'),
        ('sec-ch-ua', '"Chromium";v="158", "Not.A/Brand";v="24", "Google Chrome";v="158"'),
        ('sec-ch-ua-mobile', '?0'),
        ('Sec-Fetch-Site', 'same-origin'),
        ('Sec-Fetch-Mode', 'cors'),
        ('Sec-Fetch-Dest', 'empty'),
        ('Referer', 'https://match.yuanrenxue.cn/match/4'),
        ('Accept-Encoding', 'gzip, deflate, br, zstd'),
        ('Accept-Language', 'zh-CN,zh;q=0.9'),
        ('Cookie', COOKIE),
    ])


def dump_info(info):
    """分析 info 字段的结构"""
    print('  info 类型: {}'.format(type(info).__name__))
    if isinstance(info, str):
        print('  info 长度: {}'.format(len(info)))
        print('  info 原文: {}'.format(info[:500]))
        # 常见套路逐一探测: base64 / hex / 十六进制 unicode 转义
        import base64
        import binascii
        try:
            raw = base64.b64decode(info)
            print('  base64 解码(hex): {}'.format(binascii.hexlify(raw)[:120]))
            print('  base64 解码(utf-8 尝试): {}'.format(raw.decode('utf-8', 'replace')[:300]))
        except Exception as e:
            print('  base64 解码失败: {}'.format(e))
        # \\u 转义形式
        if '\\u' in info or '%u' in info:
            print('  疑似 unicode 转义')
    else:
        print('  info 内容: {}'.format(json.dumps(info, ensure_ascii=False)[:800]))


def main():
    sess = cr.Session(impersonate='chrome')
    r = sess.get(BASE, params={'page': 2, 'pageSize': 10, 'kw': ''},
                 headers=browser_headers(), timeout=15)
    print('HTTP {}\n'.format(r.status_code))
    print('== raw text (前 1000 字符) ==')
    print(r.text[:1000])
    print('\n== JSON 解析 ==')
    try:
        j = r.json()
        print('顶层键: {}'.format(list(j.keys())))
        for k, v in j.items():
            if k == 'info':
                print('[info 字段深入分析]')
                dump_info(v)
            else:
                print('{}: {}'.format(k, json.dumps(v, ensure_ascii=False)[:300]))
    except Exception as e:
        print('JSON 解析失败: {}'.format(e))


if __name__ == '__main__':
    main()
