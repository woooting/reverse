# -*- coding: utf-8 -*-
# 提取第一个 OB 模块的完整结构：向前找字符串数组定义
import os

_HERE = os.path.dirname(os.path.abspath(__file__))
data = open(os.path.join(_HERE, 'index-42e51312.js'), encoding='utf-8', errors='replace').read()

iife = 1185518  # 第一个旋转 IIFE 的 push/shift 位置
# 向前找数组的开头（'[' 大数组）
seg_start = data.rfind('var ', max(0, iife - 8000), iife)
print('模块起点附近:')
print(repr(data[seg_start:seg_start + 400]))
print()
# 找数组结束（'];'）
arr_end = data.find('];', seg_start)
print('数组长度约:', arr_end - seg_start)
print()
# 旋转 IIFE 完整体（到 '}();'）
rot_end = data.find('}();', iife) + 4
print('旋转 IIFE 结束 at', rot_end)
print(repr(data[rot_end:rot_end + 600]))
