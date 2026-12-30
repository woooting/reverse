# -*- coding: utf-8 -*-
"""页面魔改版 MD5 的 Python 移植（chrsz=16 变体，与 eval_code.js 逐函数对拍移植）
已知答案:
  hex_md5('abc')          = 5c3365c2c6df875e9d2d1698fef70524 (JS 实测)
  hex_md5('1796794432000') = 35df06248c92435fabd1d50648cdc694 (浏览器抓包实测)
"""
import os
import re


def s32(x):
    """模拟 JS 32 位有符号整数环绕"""
    x &= 0xFFFFFFFF
    return x - 0x100000000 if x >= 0x80000000 else x


def safe_add(a, d):
    c = (a & 65535) + (d & 65535)
    b = (a >> 16) + (d >> 16) + (c >> 16)  # Python 负数 >> 与 JS 算术右移一致
    return s32((b << 16) | (c & 65535))


def bit_rol(a, b):
    return s32((s32(a << b)) | ((a & 0xFFFFFFFF) >> (32 - b)))  # JS: (a<<b)|(a>>>(32-b))


def md5_cmn(h, e, d, c, g, f):
    return safe_add(bit_rol(safe_add(safe_add(e, h), safe_add(c, f)), g), d)


def md5_ff(g, f, k, j, e, i, h):
    return md5_cmn(s32((f & k) | (~f & j)), g, f, e, i, h)


def md5_gg(g, f, k, j, e, i, h):
    return md5_cmn(s32((f & j) | (k & ~j)), g, f, e, i, h)


def md5_hh(g, f, k, j, e, i, h):
    return md5_cmn(s32(f ^ k ^ j), g, f, e, i, h)


def md5_ii(g, f, k, j, e, i, h):
    return md5_cmn(s32(k ^ (f | ~j)), g, f, e, i, h)


FN = {'ff': md5_ff, 'gg': md5_gg, 'hh': md5_hh, 'ii': md5_ii}

# 64 步 (轮函数, p[g+i], 移位, 常数) —— 从 eval_code.js 现场抽取，杜绝手误
def _load_steps():
    path = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'eval_code.js')
    code = open(path, encoding='utf-8').read()
    steps = []
    for m in re.finditer(r"md5_(ff|gg|hh|ii)\(\w,\w,\w,\w,p\[g\+(\d+)\],(\d+),(-?\d+)\)", code):
        steps.append((m.group(1), int(m.group(2)), int(m.group(3)), int(m.group(4))))
    assert len(steps) == 64, 'steps=%d' % len(steps)
    return steps


STEPS = _load_steps()


def str2binl(s, chrsz=16):
    c = {}
    a = (1 << chrsz) - 1
    for b in range(0, len(s) * chrsz, chrsz):
        c[b >> 5] = s32(c.get(b >> 5, 0) | ((ord(s[b // chrsz]) & a) << (b % 32)))
    return c


def core_md5(p, k):
    p = dict(p)
    p[k >> 5] = s32(p.get(k >> 5, 0) | (128 << (k % 32)))
    p[(((k + 64) >> 9) << 4) + 14] = k
    o, n, m, l = 1732584193, -271733879, -1732584194, 271733878
    ring = ['o', 'n', 'm', 'l']          # 参数环顺序
    order = ['o', 'l', 'm', 'n']          # 每 4 步的赋值目标顺序
    for g in range(0, max(p) + 1, 16):
        v = {'o': o, 'n': n, 'm': m, 'l': l}
        for s in range(4):
            j0, h0, f0, e0 = v['o'], v['n'], v['m'], v['l']  # 快照
        j0, h0, f0, e0 = o, n, m, l
        for s in range(64):
            fn, gi, sh, cst = STEPS[s]
            tgt = order[s % 4]
            ri = ring.index(tgt)
            g_, f_, k_, j_ = (v[ring[ri % 4]], v[ring[(ri + 1) % 4]],
                              v[ring[(ri + 2) % 4]], v[ring[(ri + 3) % 4]])
            v[tgt] = FN[fn](g_, f_, k_, j_, p.get(g + gi, 0), sh, cst)
        o = safe_add(v['o'], j0)
        n = safe_add(v['n'], h0)
        m = safe_add(v['m'], f0)
        l = safe_add(v['l'], e0)
    return [o, n, m, l]


def binl2hex(c):
    b = '0123456789abcdef'
    d = ''
    for a in range(len(c) * 4):
        d += b[(c[a >> 2] >> ((a % 4) * 8 + 4)) & 15] + b[(c[a >> 2] >> ((a % 4) * 8)) & 15]
    return d


def hex_md5(s):
    return binl2hex(core_md5(str2binl(s), len(s) * 16))


if __name__ == '__main__':
    print(hex_md5('abc'), '== 5c3365c2c6df875e9d2d1698fef70524 ?')
    print(hex_md5('1796794432000'), '== 35df06248c92435fabd1d50648cdc694 ?')
