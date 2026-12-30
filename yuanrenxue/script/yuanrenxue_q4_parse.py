# -*- coding: utf-8 -*-
"""
题4 第二步: 解析 info 里的 HTML 结构, 提取所有 base64 PNG, 统计 distinct 图片并落盘
"""
import base64
import hashlib
import json
import os
import re
import sys
from collections import OrderedDict, Counter
from curl_cffi import requests as cr

sys.stdout.reconfigure(encoding='utf-8')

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

OUT_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'work', 'q4_images')
IMG_RE = re.compile(r'<img[^>]*src="data:image/png;base64,([^"]+)"[^>]*>')


def browser_headers():
    return OrderedDict([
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


def main():
    os.makedirs(OUT_DIR, exist_ok=True)
    sess = cr.Session(impersonate='chrome')

    distinct = {}   # md5 -> (序号, b64, 次数)
    order = []      # 按首次出现顺序记录 (页, md5)

    for page in range(1, 6):
        r = sess.get(BASE, params={'page': page, 'pageSize': 10, 'kw': ''},
                     headers=browser_headers(), timeout=15)
        j = r.json()
        info = j.get('info', '')
        imgs = IMG_RE.findall(info)
        # 打印 HTML 骨架(去掉 base64 正文, 看结构)
        skeleton = IMG_RE.sub(lambda m: '<img src="data:image/png;base64,[{}]"/>'.format(m.group(1)[:20]), info)
        print('== page {} ==  img 数量: {}  key/value/iv: {}/{}/{}'.format(
            page, len(imgs), j.get('key'), j.get('value'), j.get('iv')))
        print('  骨架(前600): {}'.format(skeleton[:600]))
        for b64 in imgs:
            h = hashlib.md5(b64.encode()).hexdigest()[:10]
            if h not in distinct:
                distinct[h] = [len(distinct) + 1, b64, 0]
            distinct[h][2] += 1
            order.append((page, h))

    print('\n== distinct 图片: {} 张 =='.format(len(distinct)))
    for h, (idx, b64, cnt) in sorted(distact_sorter(distinct)):
        raw = base64.b64decode(b64)
        path = os.path.join(OUT_DIR, 'img_{:02d}_{}.png'.format(idx, h))
        with open(path, 'wb') as f:
            f.write(raw)
        print('  img_{:02d} md5={} 出现 {} 次, {} 字节'.format(idx, h, cnt, len(raw)))

    # 每页图片指纹序列(供后续映射数字用)
    print('\n== 每页图片序列 ==')
    for page in range(1, 6):
        seq = [h for p, h in order if p == page]
        print('page {}: {}'.format(page, seq))


def distact_sorter(d):
    return sorted(d.items(), key=lambda kv: kv[1][0])


if __name__ == '__main__':
    main()
