# -*- coding: utf-8 -*-
"""
猿人学 question/1 采集脚本（完整逆向复现版）

签名算法（逆向自 match/1 页面）:
    t = Date.parse(new Date()) + 100000000        假时间戳(+27.8h)
    m = 魔改md5(str(t)) + '丨' + str(t // 1000)    魔改点: chrsz=16 按 UTF-16 码元打包
请求要点:
    - 完整浏览器头（referer/x-requested-with/UA 均需）
    - m 时效很短, 每页现算
    - 第 5 页 UA 必须改为 yuanrenxue
"""
import time
import requests
from mod_md5 import hex_md5

BASE = 'https://match.yuanrenxue.cn/api/question/1'
UA_BROWSER = ('Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 '
              '(KHTML, like Gecko) Chrome/158.0.0.0 Safari/537.36')
UA_PAGE5 = 'yuanrenxue'

HEADERS = {
    'accept': 'application/json, text/javascript, */*; q=0.01',
    'accept-language': 'zh-CN,zh;q=0.9',
    'priority': 'u=1, i',
    'referer': 'https://match.yuanrenxue.cn/match/1',
    'sec-ch-ua': '"Chromium";v="158", "Not.A/Brand";v="24", "Google Chrome";v="158"',
    'sec-ch-ua-mobile': '?0',
    'sec-ch-ua-platform': '"Windows"',
    'sec-fetch-dest': 'empty',
    'sec-fetch-mode': 'cors',
    'sec-fetch-site': 'same-origin',
    'user-agent': UA_BROWSER,
    'x-requested-with': 'XMLHttpRequest',
}
COOKIES = {
    'sessionid': 'wu8628lv8wrd2k90mq37rzgoq6ztkbgq',
    'Hm_lvt_434c501fe98c1a8ec74b813751d4e3e3': '1796635391',
    'Hm_lvt_f80b2b389f44bbfb3bfe1704817d44e0': '1796606680,1796691304',
    'HMACCOUNT': 'E881707DA9D81FF3',
    'Hm_lpvt_f80b2b389f44bbfb3bfe1704817d44e0': '1796693413',
}


def gen_m():
    """复现页面: t = Date.parse(new Date()) + 1e8; m = md5(str(t)) + '丨' + t/1000"""
    now_ms = int(time.time() * 1000)
    t = (now_ms // 1000) * 1000 + 100000000  # 整千毫秒, 保证 md5 与秒互相还原一致
    return '{}丨{}'.format(hex_md5(str(t)), t // 1000)


def fetch(page):
    h = dict(HEADERS)
    if page == 5:
        h['user-agent'] = UA_PAGE5
    r = requests.get(BASE, params={'page': page, 'pageSize': 10, 'kw': '', 'm': gen_m()},
                     headers=h, cookies=COOKIES, timeout=15)
    return r.json()


def main():
    total = 0
    for page in range(1, 6):
        j = fetch(page)
        if j.get('status') not in (0, None) and 'error' in j:
            print('page {} 失败: {}'.format(page, j))
            continue
        vals = [item.get('value') if isinstance(item, dict) else item
                for item in (j.get('data') or [])]
        print('page {}: {}'.format(page, vals))
        if page <= 4:
            total += sum(vals)
        time.sleep(1)
    print('\n前四页数值之和 =', total)


if __name__ == '__main__':
    main()
