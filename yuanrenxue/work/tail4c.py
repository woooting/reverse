# -*- coding: utf-8 -*-
data = open('step9_pretty.js', encoding='utf-8').read()
i = data.find('function _0x4c5e03')
depth = 0
start = data.find('{', i)
k = start
while k < len(data):
    c = data[k]
    if c in '"\'':
        q = c
        k += 1
        while k < len(data) and data[k] != q:
            if data[k] == '\\':
                k += 1
            k += 1
    elif c == '{':
        depth += 1
    elif c == '}':
        depth -= 1
        if depth == 0:
            break
    k += 1
print(data[k-350:k+1])
