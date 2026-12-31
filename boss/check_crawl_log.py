# -*- coding: utf-8 -*-
"""iv8 采集日志巡检(schedule.check 用):
  - 发现异常信号(37 异常事件/网络异常/停机/终止/手动中断)-> exit 0 + 输出异常行(唤醒)
  - 采集进程(PID 由文件传入)已退出 -> exit 0 + 输出尾部日志(唤醒收尾)
  - 一切正常 -> exit 1(跳过,不唤醒)
"""
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
LOG = os.path.join(HERE, "iv8_crawl.log")
PID_FILE = os.path.join(HERE, "iv8_crawl.pid")

BAD_MARKS = ("[37]", "网络异常", "停机", "运行终止", "手动中断")

if not os.path.exists(LOG):
    sys.exit(1)

try:
    with open(LOG, encoding="utf-8") as f:
        tail = f.read().splitlines()[-60:]
except OSError:
    sys.exit(1)

bad = [l for l in tail if any(m in l for m in BAD_MARKS) and "token" not in l]
if bad:
    print("LOG-ANOMALY:")
    print("\n".join(bad[:8]))
    sys.exit(0)

# 日志新鲜度兜底:3 分钟无更新 = 卡死或已退出(唤醒人工确认)
import time
age = time.time() - os.path.getmtime(LOG)
if age > 180:
    print(f"LOG-STALLED({age:.0f}s 无更新,进程疑似卡死或退出)")
    print("\n".join(tail[-6:]))
    sys.exit(0)

sys.exit(1)
