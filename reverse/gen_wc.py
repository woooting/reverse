# -*- coding: utf-8 -*-
"""
w-C 复现器：识图（乱序还原+差分）+ userresponse 编码 + 轨迹编码 + 拟人轨迹
来源：slide.decoded.js 静态逆向（Ut 置换 / H 函数 / BBEl 函数 / 轨迹三元组格式）
"""
import hashlib
import random
from PIL import Image, ImageChops

# ---------- Ut 乱序置换（slide.js 硬编码常量） ----------
def gen_ut():
    e = [int(x) for x in "6_11_7_10_4_12_3_1_0_5_2_9_8".split("_")]
    n = []
    for r in range(52):
        t = 2 * e[int(r % 26 / 2)] + r % 2
        if int(r / 2) % 2 == 0:
            t += (-1 if r % 2 else 1)
        t += 26 if r < 26 else 0
        n.append(t)
    return n

UT = gen_ut()

def unscramble(img: Image.Image) -> Image.Image:
    """按 Ut 还原乱序图：源块 (Ut[i]%26*12+1, 上/下半) 10x(h/2) → 目标 (i%26*10, 上/下半)"""
    w, h = img.size
    out = Image.new("RGB", (260, h))
    half = h // 2
    px_src = img.load()
    px_dst = out.load()
    for i in range(52):
        sx = UT[i] % 26 * 12 + 1
        sy = half if UT[i] > 25 else 0
        dx = i % 26 * 10
        dy = half if i > 25 else 0
        for xx in range(10):
            for yy in range(half):
                px_dst[dx + xx, dy + yy] = px_src[sx + xx, sy + yy]
    return out


def find_gap_x(bg: Image.Image, fullbg: Image.Image) -> int:
    """差分还原后的 bg 与 fullbg，返回缺口左边缘 x"""
    diff = ImageChops.difference(bg.convert("RGB"), fullbg.convert("RGB"))
    px = diff.load()
    w, h = diff.size
    cols = []
    for x in range(w):
        cnt = sum(1 for y in range(h)
                  if sum(px[x, y]) > 120)          # 显著差异像素数
        cols.append(cnt)
    # 找连续高差异区（缺口宽 ~60px），左边缘 = 首个超阈值列
    TH = max(10, max(cols) // 4)
    run = 0
    for x in range(w):
        if cols[x] >= TH:
            run += 1
            if run >= 4:                            # 连续4列确认
                return x - 3
        else:
            run = 0
    return cols.index(max(cols))


# ---------- H：userresponse 编码（slide.js function H 完整移植） ----------
def encode_userresponse(distance: float, challenge: str) -> str:
    def c36(ch):
        o = ord(ch)
        return o - 87 if o > 57 else o - 48
    n2 = challenge[-2:]
    n = 36 * c36(n2[0]) + c36(n2[1])
    a = round(distance) + n
    buckets = [[] for _ in range(5)]
    seen = set()
    u = 0
    for ch in challenge[:-2]:
        if ch not in seen:
            seen.add(ch)
            buckets[u].append(ch)
            u = 0 if u + 1 == 5 else u + 1
    f, d, res, g = a, 4, "", [1, 2, 5, 10, 50]
    while 0 < f:
        if 0 <= f - g[d]:
            res += buckets[d][random.randrange(len(buckets[d]))]
            f -= g[d]
        else:
            buckets.pop(d)
            g.pop(d)
            d -= 1
    return res


# ---------- BBEl：轨迹编码（与 w-B 的 tt 同款二次多项式插入） ----------
def bb_el(t: str, c: list, s: str) -> str:
    if not c or not s:
        return t
    c0, c2, c4 = c[0], c[2], c[4]
    o = t
    i = 0
    while True:
        hex2 = s[i:i + 2]
        if not hex2 or len(hex2) < 2:
            break
        i += 2
        x = int(hex2, 16)
        ch = chr(x)
        l = (c0 * x * x + c2 * x + c4) % len(t)
        o = o[:l] + ch + o[l:]
    return o


# ---------- 拟人轨迹生成（按 2026-12-18 浏览器实测形状校准） ----------
def gen_track(u: int, scale: float = 1.0) -> list:
    """生成绝对轨迹点 [[x,y,t],...]，坐标 = 相对按下点位移（松手时 x≈u）。
    实测形状：点0=[-61,-25,0]（按下点在拼图右下 61,25），点1=[0,0,0]，
    中段每步 1~2px、dt 0~5ms、y±1 抖、偶有停顿，尾部微回拉后到达 u。"""
    # 步进序列：从 0 走到 u，dx 主体 1~2，偶发 3（加速段）与 -1（回抖）
    steps, x = [], 0
    while x < u:
        r = random.random()
        if x < u * 0.15:                      # 起手慢
            dx = 1
        elif x > u * 0.85:                    # 收尾减速
            dx = random.choice([1, 1, 1, -1])
        else:                                 # 巡航段
            dx = random.choice([1, 1, 1, 1, 2, 2, 2, 3, -1])
        if dx > 0 and x + dx > u:
            dx = max(1, u - x) if random.random() < 0.7 else dx
        x += dx
        dt = random.choices([0, 1, 2, 3, 4, 5], weights=[1, 4, 4, 3, 2, 1])[0]
        if random.random() < 0.09:            # 停顿（人类时长主要来源）
            dt += random.randint(80, 400)
        steps.append([dx, dt])
    # 回拉：末端 3~4 点 -1
    for _ in range(random.randint(3, 4)):
        steps.append([-1, random.randint(0, 5)])
    steps.append([max(1, u - sum(s[0] for s in steps)), random.randint(0, 4)])  # 归位到 u

    # 组装绝对轨迹（首延迟 8~20ms，y 漂移限制在 ±3）
    t = random.randint(8, 20)
    pts = [[-random.randint(58, 64), -random.randint(22, 28), 0], [0, 0, 0]]
    x = y = 0
    for dx, dt in steps:
        x += dx
        y += random.choice([-1, 0, 0, 0, 0, 1])
        y = max(-3, min(3, y))                      # random walk 拉回
        t += dt
        pts.append([x, y, t])
    pts[-1][0] = u                                  # 终点精确落在 u
    return pts


# ---------- 轨迹编码（$_FDd 完整移植：差分 + 字典 + 66字符表 + 三段式） ----------
TRACK_CHARS = "()*,-./0123456789:?@ABCDEFGHIJKLMNOPQRSTUVWXYZ_abcdefghijklmnopqr"
TRACK_DICT = [[1, 0], [2, 0], [1, -1], [1, 1], [0, 1], [0, -1], [3, 0], [2, -1], [2, 1]]
DICT_CH = "stuvwxyz~"


def _enc_num(t: int) -> str:
    """数字 → 66 字符表编码：负数"!"前缀，|t|>=66 加"$"+高位"""
    base = len(TRACK_CHARS)
    i = abs(t)
    hi = i // base
    if hi >= base:
        hi = base - 1
    hi_ch = TRACK_CHARS[hi] if hi else ""
    return ("!" if t < 0 else "") + ("$" if hi_ch else "") + hi_ch + TRACK_CHARS[i % base]


def track_to_string(pts: list) -> str:
    """pts: [[x,y,t],...] 绝对轨迹 → x串!!y串!!t串"""
    # 1. 差分：相邻点差值，dx=dy=0 时只累计 dt
    delta, acc = [], 0
    for s in range(len(pts) - 1):
        dx = round(pts[s + 1][0] - pts[s][0])
        dy = round(pts[s + 1][1] - pts[s][1])
        dt = round(pts[s + 1][2] - pts[s][2])
        if dx == 0 and dy == 0 and dt == 0:
            continue
        if dx == 0 and dy == 0:
            acc += dt
        else:
            delta.append([dx, dy, dt + acc])
            acc = 0
    if acc:
        delta.append([dx, dy, acc])
    # 2. 字典命中 / 3. 三段拼接
    xs, ys, ts = [], [], []
    for dx, dy, dt in delta:
        hit = next((DICT_CH[i] for i, d in enumerate(TRACK_DICT)
                    if d[0] == dx and d[1] == dy), None)
        if hit is not None:
            ys.append(hit)                       # 字典字符进 y 段（JS 里 push 进 i）
        else:
            xs.append(_enc_num(dx))
            ys.append(_enc_num(dy))
        ts.append(_enc_num(dt))
    return "".join(xs) + "!!" + "".join(ys) + "!!" + "".join(ts)


def decode_track(fd: str) -> list:
    """fd 三段串 → 差分三元组列表（调试/验证用）"""
    xs_s, ys_s, ts_s = fd.split("!!")

    def parse(seg):
        """纯数值字符流 → 数值列表（'!'负前缀 '$'高位前缀）"""
        vals, i = [], 0
        while i < len(seg):
            neg = seg[i] == "!"
            if neg:
                i += 1
            hi = 0
            if seg[i] == "$":
                hi = TRACK_CHARS.index(seg[i + 1])
                i += 2
            v = hi * len(TRACK_CHARS) + TRACK_CHARS.index(seg[i])
            vals.append(-v if neg else v)
            i += 1
        return vals

    xs, ts = parse(xs_s), parse(ts_s)
    # y 段是字典字符与数值混排，流式解析
    delta, xi, i = [], 0, 0
    for dt in ts:
        ch = ys_s[i]
        if ch in DICT_CH:                      # 字典命中：dx,dy 查表
            d = TRACK_DICT[DICT_CH.index(ch)]
            delta.append([d[0], d[1], dt])
            i += 1
        else:                                   # 未命中：y 段数值 + 消费一个 x 段数值
            j = i
            neg = ch == "!"
            if neg:
                j += 1
            if ys_s[j] == "$":
                y = TRACK_CHARS.index(ys_s[j + 1]) * len(TRACK_CHARS) \
                    + TRACK_CHARS.index(ys_s[j + 2])
                i = j + 3
            else:
                y = TRACK_CHARS.index(ys_s[j])
                i = j + 1
            delta.append([xs[xi], -y if neg else y, dt])
            xi += 1
    return delta


if __name__ == "__main__":
    print("Ut[:13] =", UT[:13])
    print("Ut 长度:", len(UT), "上界:", max(UT), "去重:", len(set(UT)))
    # 自测 userresponse 可逆性
    r = encode_userresponse(100, "eb4c5f89880a71ee151e98b477fb96d88q")
    print("userresponse(100) =", r, "长度", len(r))
