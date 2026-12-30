# -*- coding: utf-8 -*-
"""
猿人学 question/4 完整解题脚本（题4: 雪碧图、样式干扰）

响应机制:
    info = HTML 片段, 每页 10 个 <td>, 每条数值 6 位数字, 每位数字一张 base64 PNG 小图。
    反爬点 1(干扰图): 混入假数据图片, class = 标准md5(base64(key+value).去padding),
             前端 success 回调里 $(j_key).css('display','none') 隐藏它们。按 class 过滤即可。
    反爬点 2(样式干扰/顺序): HTML 里 img 写入顺序是乱的! 每张 img 带 style="left:Xpx",
             CSS 槽宽 8.5px(.img_number{width:8.5px}), left/8.5 = 该字符相对 HTML 位置的位移位数。
             视觉位置 = HTML索引 + round(left/8.5), 浏览器按此渲染出正确顺序。
             按 HTML 顺序拼接 -> 数字顺序错误(每次请求乱序不同)。
    page5 需将 UA 改为 yuanrenxue。

数字识别(免 OCR):
    图片字节级全不同(动态渲染), 但裁 bbox 归一化后同数字像素网格完全一致 -> 聚类恰好 10 类。
    形状->数字映射 不用视觉模型(实测认错 8/10), 用页面真值做多重集联立求解(见 docs 笔记)。

自检: page1 解析结果与浏览器截图真值对照, 10/10 通过才继续。
"""
import base64
import hashlib
import json
import os
import re
import sys
import time
from collections import OrderedDict

from curl_cffi import requests as cr
from PIL import Image

sys.stdout.reconfigure(encoding='utf-8')

BASE = 'https://match.yuanrenxue.cn/api/question/4'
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
          'Hm_lpvt_f80b2b389f44bbfb3bfe1704817d44e0=1796785328')

# img 完整属性: src + class(img_number <md5>) + style(left:Xpx)
IMG_RE = re.compile(r'<img[^>]*src="data:image/png;base64,([^"]+)"[^>]*'
                    r'class="img_number ([0-9a-f]+)"[^>]*style="left:(-?[0-9.]+)px"')
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CACHE_DIR = os.path.join(ROOT, 'work', 'q4_cache')
SLOT_PX = 8.5   # .img_number{width:8.5px} 数字槽宽

# 浏览器截图真值(用于映射校准与自检)
PAGE1_TRUE = ['281796', '937289', '655844', '569449', '847005',
              '978466', '605967', '851232', '679995', '591781']


def browser_headers(ua):
    return OrderedDict([
        ('Pragma', 'no-cache'),
        ('Cache-Control', 'no-cache'),
        ('sec-ch-ua-platform', '"Windows"'),
        ('X-Requested-With', 'XMLHttpRequest'),
        ('User-Agent', ua),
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


def noise_class(key, value):
    """干扰类 = 标准md5(base64(key+value).去padding), 与前端 hex_md5(btoa(key+value).replace(/=/g,'')) 一致"""
    b64 = base64.b64encode((key + value).encode()).decode().rstrip('=')
    return hashlib.md5(b64.encode()).hexdigest()


def pixel_shape(b64):
    """PNG -> 裁 bbox 归一化后的笔画像素网格(形状指纹)
    前景=橙红渐变数字(R-G 差值大), 背景=米色(RGB 接近)"""
    img = Image.open(__import__('io').BytesIO(base64.b64decode(b64))).convert('RGBA')
    w, h = img.size
    px = img.load()
    grid = [[1 if (px[x, y][0] - px[x, y][1] > 40) else 0 for x in range(w)] for y in range(h)]
    xs = [x for y in range(h) for x in range(w) if grid[y][x]]
    if not xs:
        return ()
    ys = [y for y in range(h) for x in range(w) if grid[y][x]]
    x0, x1, y0, y1 = min(xs), max(xs), min(ys), max(ys)
    return tuple(tuple(row[x0:x1 + 1]) for row in grid[y0:y1 + 1])


def fetch_pages():
    """采集 5 页(带本地缓存), 返回 {page: [[(left, shape), ...] 每行真实图, ...]}"""
    os.makedirs(CACHE_DIR, exist_ok=True)
    sess = cr.Session(impersonate='chrome')
    pages = {}
    for page in range(1, 6):
        cache = os.path.join(CACHE_DIR, 'page{}.json'.format(page))
        if os.path.exists(cache):
            with open(cache, 'r', encoding='utf-8') as f:
                j = json.load(f)
        else:
            ua = UA_LAST if page == 5 else UA_BROWSER
            r = sess.get(BASE, params={'page': page, 'pageSize': 10, 'kw': ''},
                         headers=browser_headers(ua), timeout=15)
            j = r.json()
            with open(cache, 'w', encoding='utf-8') as f:
                json.dump(j, f)
            time.sleep(1)
        nc = noise_class(j['key'], j['value'])
        rows = []
        for td_html in re.findall(r'<td>(.*?)</td>', j['info'], re.S):
            imgs = [(float(left), pixel_shape(b64)) for b64, cls, left in IMG_RE.findall(td_html)
                    if cls != nc]
            rows.append(imgs)
        pages[page] = rows
    return pages


def calibrate(pages):
    """用 page1 浏览器真值联立求解 形状->数字 映射(多重集约束, 唯一解)"""
    shapes = {}   # shape -> 编号(按首次出现)
    rows = []
    for seq in pages[1]:
        row = []
        for _, shape in seq:
            if shape not in shapes:
                shapes[shape] = len(shapes)
            row.append(shapes[shape])
        rows.append(row)
    n = len(shapes)

    # 约束求解: 每行形状多重集 == 真值数字多重集
    from collections import Counter
    import itertools
    digit_of = {}                       # shape编号 -> 数字字符
    pool = [None] * n
    def bt(i):
        if i == n:
            return all(Counter(''.join(pool[k] for k in row)) == Counter(t)
                       for row, t in zip(rows, PAGE1_TRUE))
        for d in '0123456789':
            if d in pool[:i]:
                continue
            pool[i] = d
            # 剪枝: 已出现形状的行内计数不得超真值
            ok = True
            for row, t in zip(rows, PAGE1_TRUE):
                cnt = Counter(pool[k] for k in row if pool[k] is not None)
                if any(cnt[c] > t.count(c) for c in cnt):
                    ok = False
                    break
            if ok and bt(i + 1):
                return True
            pool[i] = None
        return False
    if not bt(0):
        raise RuntimeError('形状->数字映射求解失败')
    return {shape: pool[idx] for shape, idx in shapes.items()}


def row_value(seq, shape_digit):
    """视觉位 = HTML索引 + round(left/8.5), 按视觉位排序得真实数字序"""
    vis = sorted(range(len(seq)), key=lambda k: (k + round(seq[k][0] / SLOT_PX), k))
    return int(''.join(shape_digit[seq[k][1]] for k in vis))


def main():
    pages = fetch_pages()
    shape_digit = calibrate(pages)

    # 自检: page1 与浏览器截图真值对照
    hits = sum(str(row_value(seq, shape_digit)) == t
               for seq, t in zip(pages[1], PAGE1_TRUE))
    print('自检 page1: {}/10 与浏览器一致'.format(hits))
    if hits != 10:
        print('!! 自检失败, 结果不可信')
        return

    total = 0
    for page in range(1, 6):
        vals = [row_value(seq, shape_digit) for seq in pages[page]]
        print('page {}: {} 合计={}'.format(page, vals, sum(vals)))
        total += sum(vals)
    print('\n5 页数值之和 =', total)


if __name__ == '__main__':
    main()
