# -*- coding: utf-8 -*-
import os
import re

_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
data = open(os.path.join(_ROOT, 'index-42e51312.js'), encoding='utf-8', errors='replace').read()
print('len:', len(data))

pats = [
    r'atob',
    r'unescape',
    r'0x[0-9a-f]{1,2}\s*,\s*0x',          # 十六进制数组
    r'charCodeAt.{0,40}\^',                # XOR 特征
    r'String\.fromCharCode',
]
for pat in pats:
    ms = [m.start() for m in re.finditer(pat, data)]
    print(pat, '->', len(ms), ms[:8])

# 找三参解码函数定义（n(0, 820, "9tv%") 的 n）
for m in re.finditer(r'function (\w)\((\w),\s*(\w),\s*(\w)\)\s*\{\s*return\s+\w+\(\2\s*-\s*0x', data):
    print('解码函数候选:', m.group(0)[:80], 'at', m.start())

# 找 push/shift 旋转特征
for m in re.finditer(r'\.push\(.{0,20}\.shift\(\)\)', data):
    print('旋转IIFE at', m.start(), repr(data[m.start()-120:m.start()+60]))
