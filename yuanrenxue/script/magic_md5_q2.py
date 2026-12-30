# -*- coding: utf-8 -*-
"""
猿人学题2 魔改 MD5（逆向自 /api/question/2 返回的混淆 JS）

标准 MD5 基础上篡改 3 个加法常量:
    T[8]  = 1770010416      (原 1770035416)
    T[14] = -1502882290     (原 -1502002290)
    T[63] = -343485441      (原 -343485551)
验证: magic_md5('1796709998788') == 'f2722a460de6679b57b5c45dcbd51ffa'
"""
import struct
import math


def magic_md5(msg):
    T = [int(abs(math.sin(i + 1)) * 4294967296) & 0xffffffff for i in range(64)]
    T[8] = 1770010416
    T[14] = (-1502882290) & 0xffffffff
    T[63] = (-343485441) & 0xffffffff

    S = ([7, 12, 17, 22] * 4 + [5, 9, 14, 20] * 4 +
         [4, 11, 16, 23] * 4 + [6, 10, 15, 21] * 4)
    IDX = (list(range(16)) +
           [1, 6, 11, 0, 5, 10, 15, 4, 9, 14, 3, 8, 13, 2, 7, 12] +
           [5, 8, 11, 14, 1, 4, 7, 10, 13, 0, 3, 6, 9, 12, 15, 2] +
           [0, 7, 14, 5, 12, 3, 10, 1, 8, 15, 6, 13, 4, 11, 2, 9])

    rotl = lambda x, c: ((x << c) | (x >> (32 - c))) & 0xffffffff

    data = msg.encode('utf-8')
    ml = len(data) * 8
    data += b'\x80'
    while len(data) % 64 != 56:
        data += b'\x00'
    data += struct.pack('<Q', ml)

    a0, b0, c0, d0 = 0x67452301, 0xefcdab89, 0x98badcfe, 0x10325476

    for cs in range(0, len(data), 64):
        M = struct.unpack('<16I', data[cs:cs + 64])
        A, B, C, D = a0, b0, c0, d0
        for i in range(64):
            if i < 16:
                f = (B & C) | (~B & D)
            elif i < 32:
                f = (D & B) | (~D & C)
            elif i < 48:
                f = B ^ C ^ D
            else:
                f = C ^ (B | (~D & 0xffffffff))
            f = (f + A + T[i] + M[IDX[i]]) & 0xffffffff
            A, D, C, B = D, C, B, (B + rotl(f, S[i])) & 0xffffffff
        a0 = (a0 + A) & 0xffffffff
        b0 = (b0 + B) & 0xffffffff
        c0 = (c0 + C) & 0xffffffff
        d0 = (d0 + D) & 0xffffffff

    return struct.pack('<4I', a0, b0, c0, d0).hex()


if __name__ == '__main__':
    assert magic_md5('1796709998788') == 'f2722a460de6679b57b5c45dcbd51ffa'
    print('self-test PASS')
