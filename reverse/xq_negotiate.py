# -*- coding: utf-8 -*-
"""雪球 ECDH 密钥协商：public_key 接口 → device_id + secret（存入 xq_device.json）。

统一会话入口：先访问 www.xueqiu.com 首页拿服务器下发的会话 cookie（不再硬编码旧 cookie），
再用同一个 Session 调 public_key 协商并落盘 cookie 快照 / 指纹 device_id。
"""
import sys

sys.path.insert(0, ".")
sys.stdout.reconfigure(encoding="utf-8")

from xq_session import prepare_session


def main():
    print("[xq_negotiate] 统一会话 bootstrap + 强制重新协商 ECDH...")
    sess, state = prepare_session(fresh_home=True, force_negotiate=True)
    print(f"\ndevice_id(client_id) = {state['device_id']}")
    print(f"secret = {state['secret']}")
    print(f"fp_device_id(cookie device_id) = {state['fp_device_id']}")
    print(f"cookies = {', '.join((state.get('cookies') or {}).keys())}")
    print("已写入 xq_device.json")


if __name__ == "__main__":
    main()
