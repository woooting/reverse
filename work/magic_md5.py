# -*- coding: utf-8 -*-
# 魔改 MD5 独立实现（交叉验证）
import struct
import math

def magic_md5(msg: str) -> str:
    # 魔改常量表（3 处被篡改）
    T = [int(abs(math.sin(i + 1)) * 4294967296) & 0xffffffff for i in range(64)]
    T[8] = 1770010416        # 原 1770035416
    T[14] = (-1502882290) & 0xffffffff   # 原 -1502002290
    T[63] = (-343485441) & 0xffffffff    # 原 -343485551

    s = [7, 12, 17, 22] * 4 + [5, 9, 14, 20] * 4 + [4, 11, 16, 23] * 4 + [6, 10, 15, 21] * 4

    def rotl(x, c): return ((x << c) | (x >> (32 - c))) & 0xffffffff

    data = msg.encode('utf-8')
    ml = len(data) * 8
    data += b'\x80'
    while len(data) % 64 != 56:
        data += b'\x00'
    data += struct.pack('<Q', ml)

    a0, b0, c0, d0 = 0x67452301, 0xefcdab89, 0x98badcfe, 0x10325476

    FF_idx = list(range(16))
    GG_idx = [1, 6, 11, 0, 5, 10, 15, 4, 9, 14, 3, 8, 13, 2, 7, 12]
    HH_idx = [5, 8, 11, 14, 1, 4, 7, 10, 13, 0, 3, 6, 9, 12, 15, 2]
    II_idx = [0, 7, 14, 5, 12, 3, 10, 1, 8, 15, 6, 13, 4, 11, 2, 9]

    for chunk_start in range(0, len(data), 64):
        M = struct.unpack('<16I', data[chunk_start:chunk_start + 64])
        A, B, C, D = a0, b0, c0, d0
        for i in range(64):
            if i < 16:
                f = (B & C) | (~B & D)
                g = FF_idx[i]
            elif i < 32:
                f = (D & B) | (~D & C)
                g = GG_idx[i - 16]
            elif i < 48:
                f = B ^ C ^ D
                g = HH_idx[i - 32]
            else:
                f = C ^ (B | (~D & 0xffffffff))
                g = II_idx[i - 48]
            f = (f + A + T[i] + M[g]) & 0xffffffff
            A = D
            D = C
            C = B
            B = (B + rotl(f, s[i])) & 0xffffffff
        a0 = (a0 + A) & 0xffffffff
        b0 = (b0 + B) & 0xffffffff
        c0 = (c0 + C) & 0xffffffff
        d0 = (d0 + D) & 0xffffffff

    return struct.pack('<4I', a0, b0, c0, d0).hex()

if __name__ == '__main__':
    ts = '1796709998788'
    print('magic_md5(ts)      =', magic_md5(ts))
    print('还原代码输出        = f2722a460de6679b57b5c45dcbd51ffa')
    print('匹配:', magic_md5(ts) == 'f2722a460de6679b57b5c45dcbd51ffa')
    print()
    print('最终 cookie: m=' + magic_md5(ts) + '|' + ts + '; path=/')
