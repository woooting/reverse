# -*- coding: utf-8 -*-
"""用贝塞尔曲线轨迹跑 wc_try 全链路 N 轮，统计通过率
用法：python bezier_test.py [轮数]"""
import sys
import time

import wc_try
from bezier_track import gen_track_bezier, gen_track_bezier_human

sys.stdout.reconfigure(encoding="utf-8")


def main():
    n = int(sys.argv[1]) if len(sys.argv) > 1 else 5
    mode = sys.argv[2] if len(sys.argv) > 2 else "human"
    fn = gen_track_bezier_human if mode == "human" else gen_track_bezier
    ok = 0
    for i in range(n):
        print(f"\n===== 第 {i + 1}/{n} 轮（贝塞尔轨迹/{mode}） =====")
        try:
            r = wc_try.main(track_gen=fn)
            if r:
                ok += 1
                print(f"  ✓ 第 {i + 1} 轮通过 validate={r['validate']}")
            else:
                print(f"  ✗ 第 {i + 1} 轮未通过")
        except Exception as ex:
            print(f"  ✗ 第 {i + 1} 轮异常: {ex!r}")
        time.sleep(1)
    print(f"\n贝塞尔轨迹通过率: {ok}/{n}")


if __name__ == "__main__":
    main()
