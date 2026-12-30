# -*- coding: utf-8 -*-
import os
import re

_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
data = open(os.path.join(_ROOT, 'index-42e51312.js'), encoding='utf-8', errors='replace').read()

# 找旋转 IIFE 内部的数组函数调用（排除 M$x 内部的 return f$x() 和 f$x 定义本身）
for m in re.finditer(r'f\$\d\(\)', data):
    i = m.start()
    ctx = data[max(0, i - 80):i + 30]
    if 'return' in ctx or ('function f$' in ctx):
        continue
    print(i, repr(ctx[-75:]))
