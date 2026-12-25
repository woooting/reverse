# -*- coding: utf-8 -*-
"""复刻 window.$_zw[23] 与 window._$is 的生成。

依据：
1) 页面初始化脚本（未混淆段）第 765-767 行：
       $_aiding.$_zw.push(new Array());   # [21] 鼠标 x 轨迹数组
       $_aiding.$_zw.push(new Array());   # [22] 鼠标 y 轨迹数组
       $_aiding.$_zw.push($_t1);          # [23]
   断点处两次观测值 1797401291000 / 1797401428000 均为 1000 的整数倍，
   推断 $_t1 是整秒精度的毫秒时间戳，等价于 JS 的 Date.parse(new Date())。
2) vmp.js（eval 内混淆脚本）：
       function _0x2d5f5b(){ return new Date().valueOf(); }
       _$yw = _0x2d5f5b()['toString']();
       window['_$is'] = _$yw;
   即完整毫秒精度时间戳字符串，等价于 Date.now().toString()。
"""
import time


def gen_zw23():
    """window.$_zw[23] / $_t1：整秒精度毫秒时间戳（秒后三位为 000）。"""
    return int(time.time()) * 1000


def gen_is():
    """window._$is：完整毫秒精度时间戳字符串（13 位）。"""
    return str(int(time.time() * 1000))


def build_zw_tail():
    """还原 $_zw 尾部槽位（0..20 由更早的初始化占位）。"""
    zw = [None] * 21
    zw.append([])             # 21 鼠标 x 轨迹
    zw.append([])             # 22 鼠标 y 轨迹
    zw.append(gen_zw23())     # 23 $_t1 时间戳
    zw.append(True)           # 24 true
    zw.append(int(time.time()) * 1000)  # 25 另一个时间戳
    return zw


if __name__ == '__main__':
    zw = build_zw_tail()
    is_val = gen_is()
    print('window.$_zw[23] =', zw[23])
    print('window._$is     =', repr(is_val))
    print('is 13-digit     =', len(is_val) == 13 and is_val.isdigit())
    print('zw23 % 1000     =', zw[23] % 1000)
