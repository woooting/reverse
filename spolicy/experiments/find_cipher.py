# -*- coding: utf-8 -*-
import os
import re

_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
data = open(os.path.join(_ROOT, 'index-42e51312.js'), encoding='utf-8', errors='replace').read()

for kw in ['sigBytes', 'Uint8Array', 'ArrayBuffer', 'words[']:
    ms = [m.start() for m in re.finditer(re.escape(kw), data)]
    print(kw, '->', len(ms), ms[:10])
print()

# sigBytes 上下文（WordArray->bytes 转换，加密输出的最后一环）
for m in list(re.finditer(re.escape('sigBytes'), data))[:6]:
    i = m.start()
    print('=== at', i)
    print(repr(data[max(0, i-260):i+220]))
    print()
