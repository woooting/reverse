# -*- coding: utf-8 -*-
import os
import re

_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
data = open(os.path.join(_ROOT, 'materials', 'q2-yuanxuetang', 'resdata.txt'), encoding='utf-8').read()

# 统计解码调用次数
calls = re.findall(r'\$dbsm_0x35a0\(', data)
print('decode calls:', len(calls))

# 定位解码器函数定义
i = data.find('function $dbsm_0x35a0')
print('decoder def at:', i)

# 定位旋转 IIFE 的调用点 }($dbsm_0x38aa, 0x...)
j = data.find('}($dbsm_0x38aa')
print('rotate call at:', j)
print(repr(data[j:j+120]))

# 查看旋转 IIFE 之后、主代码之前的部分（可能还有 self-defending 等）
seg = data[j:j+2000]
# 找旋转IIFE结束的分号
depth = 0
start = j
# 从 IIFE 开始 '(' 往前找
# 直接看 j 前面的 '(function'
p = data.rfind('(function', 0, j)
print('rotate iife starts at:', p)
