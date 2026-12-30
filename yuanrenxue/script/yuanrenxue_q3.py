# -*- coding: utf-8 -*-
"""
猿人学 question/3 采集脚本（题3: 访问逻辑 - 推心置腹）

检测点: 有序 headers —— 服务器校验 user-agent -> referer -> accept-encoding -> accept-language
的相对顺序(Chrome 真实发送习惯序, 已由 Fiddler 原始报文确认)。
访问逻辑: 每页数据请求前, 先打 /api2/3(返回1x1 gif 的打点), 同一会话串行。
本版本按 Fiddler 抓到的完整原始头序逐头复刻(cookie 放最后, 与浏览器一致)。

题目要求:
    - 采集全部 5 页数据求加和
    - 最后一页 userAgent 改为 yuanrenxue
    - 必须携带 sessionid(每个登录用户答案不同)
"""
import time
from collections import OrderedDict
from curl_cffi import requests as cr

BASE = 'https://match.yuanrenxue.cn/api/question/3'
API2 = 'https://match.yuanrenxue.cn/api2/3'
UA_BROWSER = ('Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 '
              '(KHTML, like Gecko) Chrome/158.0.0.0 Safari/537.36')
UA_LAST = 'yuanrenxue'

COOKIE = ('sessionid=wu8628lv8wrd2k90mq37rzgoq6ztkbgq; '
          'Hm_lvt_434c501fe98c1a8ec74b813751d4e3e3=1796635391; '
          'Hm_lvt_f80b2b389f44bbfb3bfe1704817d44e0=1796606680,1796691304; '
          'HMACCOUNT=E881707DA9D81FF3; '
          'RM4hZBv0dDon443M=kHt8Ea+9vzWauvi8ONvFpkBsOuWcXodDt8O652WA9N7dQ6PKsGxfqbDtjqkL4nU8l'
          'MAUiUvfTu2u83+/mTqz9sjzPVgGBQltoccRP8IRbjJlDW4jyHLOFW3fq/Gp2b5e0jfRW91K0gpg4O97Cp'
          'Kvu/erlcIHL3OjHn0T59APRIK81io5i5D9p527QvistmDBQqrmi+h23oTC/QOvI+hk9I5DLHuc+teprpH'
          'rkGIghqI=; '
          'm=dc8404898b76d0506902896479f732ee|1796715370594; '
          'Hm_lpvt_f80b2b389f44bbfb3bfe1704817d44e0=1796782056')


def fidder_headers(ua, accept):
    """按 Fiddler 原始报文顺序复刻全部请求头(cookie 置尾, 与浏览器一致)"""
    return OrderedDict([
        ('pragma', 'no-cache'),
        ('cache-control', 'no-cache'),
        ('sec-ch-ua-platform', '"Windows"'),
        ('x-requested-with', 'XMLHttpRequest'),
        ('user-agent', ua),
        ('accept', accept),
        ('sec-ch-ua', '"Chromium";v="158", "Not.A/Brand";v="24", "Google Chrome";v="158"'),
        ('sec-ch-ua-mobile', '?0'),
        ('sec-fetch-site', 'same-origin'),
        ('sec-fetch-mode', 'cors'),
        ('sec-fetch-dest', 'empty'),
        ('referer', 'https://match.yuanrenxue.cn/match/3'),
        ('accept-encoding', 'gzip, deflate, br, zstd'),
        ('accept-language', 'zh-CN,zh;q=0.9'),
        ('cookie', COOKIE),
    ])


def fetch_page(sess, page):
    """复现浏览器访问逻辑: 同一会话先打 api2/3 打点 -> 再打翻页接口(完整Fiddler头序)"""
    ua = UA_LAST if page == 5 else UA_BROWSER

    r1 = sess.get(API2, headers=fidder_headers(ua, '*/*'), timeout=15)
    r2 = sess.get(BASE, params={'page': page, 'pageSize': 10, 'kw': ''},
                  headers=fidder_headers(
                      ua, 'application/json, text/javascript, */*; q=0.01'),
                  timeout=15)
    return r1, r2


def main():
    sess = cr.Session(impersonate='chrome')

    total = 0
    for page in range(1, 6):
        r1, r2 = fetch_page(sess, page)
        if r2.status_code != 200:
            print('page {}: api2={} -> question HTTP {} {}'.format(
                page, r1.status_code, r2.status_code, r2.text[:200]))
            return
        data = r2.json().get('data') or []
        print('page {}: {}'.format(page, data))
        total += sum(data)
        time.sleep(1)

    print('\n5 页数值之和 =', total)


if __name__ == '__main__':
    main()
