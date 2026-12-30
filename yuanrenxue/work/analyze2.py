# -*- coding: utf-8 -*-
import os

_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
data = open(os.path.join(_ROOT, 'materials', 'q2-yuanxuetang', 'resdata.txt'), encoding='utf-8').read()

i = data.find('var $dbsm_0x35a0')
print('decoder starts at:', i)
# 打印解码器定义结束后 800 字符（猜测边界附近内容）
print(repr(data[i:i+300]))
print('---')
# 从解码器开始做括号配对，找函数体结束
def find_func_end(s, start):
    # start 指向 'var $dbsm_0x35a0'，找到 function 之后的 '{' 开始配对
    j = s.find('function', start)
    depth = 0
    k = s.find('{', j)
    k0 = k
    in_str = None
    while k < len(s):
        c = s[k]
        if in_str:
            if c == '\\':
                k += 2
                continue
            if c == in_str:
                in_str = None
        else:
            if c in ('"', "'"):
                in_str = c
            elif c == '{':
                depth += 1
            elif c == '}':
                depth -= 1
                if depth == 0:
                    return k
        k += 1
    return -1

end = find_func_end(data, i)
print('decoder body ends at:', end)
print(repr(data[end:end+600]))
