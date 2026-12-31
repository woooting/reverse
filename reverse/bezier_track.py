# -*- coding: utf-8 -*-
"""
贝塞尔曲线拟人滑块轨迹生成器（不参考 gen_wc.gen_track 的人工校准参数）

思路：
- 路径：三次贝塞尔曲线（起终点 + 两个随机控制点，y 方向带轻微弧线）
- 速度：三次 smoothstep 缓动（慢 → 快 → 慢）+ 随机偏斜
- 采样：模拟 mousemove 事件节奏（8~18ms 一次），像素级微抖
- 只保留协议必须的轨迹外壳：首点机关 [-61,-25,0] / 第二点 [0,0,0] / 终点 x=u
输出格式与 gen_wc.gen_track 一致：[[x, y, t], ...]（x 为相对按下点位移）
"""
import random


def _bezier(p0, p1, p2, p3, t):
    mt = 1 - t
    x = (mt ** 3) * p0[0] + 3 * (mt ** 2) * t * p1[0] + 3 * mt * (t ** 2) * p2[0] + (t ** 3) * p3[0]
    y = (mt ** 3) * p0[1] + 3 * (mt ** 2) * t * p1[1] + 3 * mt * (t ** 2) * p2[1] + (t ** 3) * p3[1]
    return x, y


def gen_track_bezier(u: int, duration: int | None = None) -> list:
    """生成绝对轨迹 [[x, y, t], ...]，终点 x 精确等于 u。"""
    # 协议层外壳（浏览器轨迹结构，不是拟人参数）
    pts = [[-random.randint(58, 64), -random.randint(22, 28), 0], [0, 0, 0]]
    if u <= 0:
        return pts + [[0, 0, random.randint(80, 300)]]

    # 总时长：随距离缩放 + 随机抖动（不参考旧参数）
    if duration is None:
        duration = int(u * random.uniform(6.0, 12.0)) + random.randint(150, 450)
    duration = max(400, duration)

    # 三次贝塞尔控制点
    p0 = (0.0, 0.0)
    p3 = (float(u), random.uniform(-1.5, 1.5))
    p1 = (u * random.uniform(0.18, 0.38), random.uniform(-12, 12))
    p2 = (u * random.uniform(0.62, 0.85), random.uniform(-12, 12))

    skew = random.uniform(0.9, 1.15)            # 缓动偏斜：速度峰值不一定在正中点

    # 采样时刻：模拟 mousemove 事件节奏（8~18ms）
    times = []
    t = 0
    while t < duration:
        t = min(duration, t + random.randint(8, 18))
        times.append(t)

    start_delay = random.randint(25, 100)      # 按下后出发前的短暂延迟
    jitter_amp = max(0.4, min(1.2, u / 150))   # 像素级微抖

    for i, mt in enumerate(times):
        progress = (mt / duration) ** skew
        s = 3 * progress ** 2 - 2 * progress ** 3     # smoothstep：慢→快→慢
        bx, by = _bezier(p0, p1, p2, p3, s)

        if i == len(times) - 1:
            x, y = float(u), p3[1]             # 终点精确落到 u
        else:
            x = bx + random.uniform(-jitter_amp, jitter_amp)
            y = by + random.uniform(-jitter_amp, jitter_amp)
        pts.append([round(x), round(y), start_delay + mt])

    pts[-1][0] = int(u)
    return pts


def gen_track_bezier_human(u: int, duration: int | None = None) -> list:
    """贝塞尔路径 + 类人时间节奏（高频小 dt + 随机停顿 + 微抖），改善纯平滑轨迹过于规律的问题。"""
    pts = [[-random.randint(58, 64), -random.randint(22, 28), 0], [0, 0, 0]]
    if u <= 0:
        return pts + [[0, 0, random.randint(80, 300)]]

    if duration is None:
        duration = int(u * random.uniform(5.0, 9.0)) + random.randint(200, 450)
    duration = max(350, duration)

    p0 = (0.0, 0.0)
    p3 = (float(u), random.uniform(-1.0, 1.0))
    p1 = (u * random.uniform(0.18, 0.38), random.uniform(-5, 5))
    p2 = (u * random.uniform(0.62, 0.85), random.uniform(-5, 5))
    skew = random.uniform(0.88, 1.12)

    # 移动时间轴：高频小步（1~5ms 一次），模拟真实鼠标事件密度
    samples = []          # (移动耗时 mt, 该步 dt)
    mt = 0
    while mt < duration:
        dt = random.choices([1, 2, 3, 4, 5], weights=[3, 4, 3, 2, 1])[0]
        mt = min(duration, mt + dt)
        samples.append(mt)
        if mt >= duration:
            break

    # 插入 1~3 次停顿（在随机采样点后把时间拉长 60~250ms）——人类轨迹时长的自然来源
    n_pause = random.randint(1, 3)
    pause_at = {}
    if len(samples) > 10:
        for idx in random.sample(range(3, len(samples) - 2), min(n_pause, len(samples) - 5)):
            pause_at[idx] = random.randint(60, 250)

    start_delay = random.randint(20, 90)
    wall_t = start_delay
    prev_mt = 0
    jitter_amp = max(0.35, min(1.0, u / 180))
    last_i = len(samples) - 1
    for i, cur_mt in enumerate(samples):
        wall_t += (cur_mt - prev_mt) + pause_at.get(i, 0)
        prev_mt = cur_mt
        progress = (cur_mt / duration) ** skew
        s = 3 * progress ** 2 - 2 * progress ** 3
        bx, by = _bezier(p0, p1, p2, p3, s)
        if i == last_i:
            x, y = float(u), p3[1]
        else:
            # 停顿点不抖，其余点像素级微抖
            amp = 0.0 if i in pause_at else jitter_amp
            x = bx + random.uniform(-amp, amp)
            y = by + random.uniform(-amp, amp)
        pts.append([round(x), round(y), int(round(wall_t))])

    # 去掉时间没前进的纯重复点、强制终点
    pts[-1][0] = int(u)
    return pts


if __name__ == "__main__":
    tr = gen_track_bezier(130)
    print("纯贝塞尔 -> 点数:", len(tr), " passtime:", tr[-1][2], " 终点:", tr[-1][:2])
    print("  前 5 点:", tr[:5])
    print("  后 5 点:", tr[-5:])
    tr2 = gen_track_bezier_human(130)
    print("贝塞尔+时间节奏 -> 点数:", len(tr2), " passtime:", tr2[-1][2], " 终点:", tr2[-1][:2])
    print("  前 5 点:", tr2[:5])
    print("  后 5 点:", tr2[-5:])
