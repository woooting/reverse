# -*- coding: utf-8 -*-
"""
猿人学 question/2 采集脚本（完整逆向复现版）

页面逻辑(逆向自 match/2 题面):
    1. GET /api/question/2?page=N&pageSize=10&kw=&m=   (cookie 里无有效 m)
       -> 响应 {"data": "<混淆JS字符串>"}
    2. 浏览器 eval(混淆JS) -> 从中取服务端动态嵌入的毫秒时间戳 ts,
       计算 magic_md5(str(ts)) 种入 cookie m
    3. 原样重发请求 -> 响应 {"data": [数字数组]}

签名算法:
    ts  = 混淆JS里的 0x 开头 11 位十六进制字面量(每次响应都变, 不能自己编)
    m   = magic_md5(str(ts)) + '|' + str(ts)      <- 半角竖线, 区别于题1的全角丨
请求要点(与题1同规矩):
    - 完整浏览器头(referer/x-requested-with/UA)
    - sessionid 必带
    - 第 5 页 UA 改为 yuanrenxue
"""
import re
import time
import requests
from magic_md5_q2 import magic_md5

BASE = 'https://match.yuanrenxue.cn/api/question/2'
UA_BROWSER = ('Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 '
              '(KHTML, like Gecko) Chrome/158.0.0.0 Safari/537.36')
UA_PAGE5 = 'yuanrenxue'

HEADERS = {
    'accept': 'application/json, text/javascript, */*; q=0.01',
    'accept-language': 'zh-CN,zh;q=0.9',
    'priority': 'u=1, i',
    'referer': 'https://match.yuanrenxue.cn/match/2',
    'sec-ch-ua': '"Chromium";v="158", "Not.A;Brand";v="24", "Google Chrome";v="158"',
    'sec-ch-ua-mobile': '?0',
    'sec-ch-ua-platform': '"Windows"',
    'sec-fetch-dest': 'empty',
    'sec-fetch-mode': 'cors',
    'sec-fetch-site': 'same-origin',
    'user-agent': UA_BROWSER,
    'x-requested-with': 'XMLHttpRequest',
}


def extract_ts(js):
    """从混淆 JS 中提取服务端嵌入的毫秒时间戳(0x 开头 11 位十六进制字面量)"""
    cands = re.findall(r'0x1[0-9a-f]{10}\b', js)
    for c in cands:
        v = int(c, 16)
        if 1600000000000 <= v < 2200000000000:  # 合理毫秒时间戳范围(2020-2040)
            return v
    raise RuntimeError('未找到时间戳字面量, 候选: %s' % cands)


def gen_m(js):
    ts = extract_ts(js)
    return '{}|{}'.format(magic_md5(str(ts)), ts)


def fetch_page(sess, page):
    """复现页面: 先请求 -> 若返回混淆JS则种cookie后重发"""
    h = dict(HEADERS)
    if page == 5:
        h['user-agent'] = UA_PAGE5

    def once():
        return sess.get(BASE, params={'page': page, 'pageSize': 10, 'kw': '', 'm': ''},
                        headers=h, timeout=15).json()

    j = once()
    if isinstance(j.get('data'), str):
        # 拿到混淆 JS: 提取 ts -> 种 cookie m -> 重发
        m = gen_m(j['data'])
        sess.cookies.set('m', m)
        print('  [签名] ts 提取成功, cookie m = {}'.format(m))
        j = once()
    return j


def main():
    sess = requests.Session()
    sess.cookies.set('sessionid', 'wu8628lv8wrd2k90mq37rzgoq6ztkbgq')

    total = 0
    for page in range(1, 6):
        j = fetch_page(sess, page)
        vals = j.get('data') or []
        print('page {}: {}'.format(page, vals))
        total += sum(vals)
        time.sleep(1)

    print('\n5 页数值之和 =', total)


if __name__ == '__main__':
    main()
