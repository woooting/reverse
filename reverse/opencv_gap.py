# -*- coding: utf-8 -*-
"""
OpenCV 版「第一步：识图找缺口」最小实现

输入（默认是 wc_try.py 已用 Ut 置换还原过的 260×160 图）：
  gap_bg.png      带缺口背景图
  gap_fullbg.png  完整背景图
可选：
  --slice slice.png   缺口小图（模板匹配用）

两种定位方式：
  A. 差分法（默认，无需 slice）：
     cv2.absdiff → 三通道差值和 > 120 → 二值化 → cv2.reduce 列投影
     → 连续 >=4 列高差异区 → 左边缘 x
  B. 模板匹配（--slice）：
     cv2.matchTemplate(slice, fullbg, ...) → 最相似位置 x

最后：间距 u = gap_x - 5（拼图初始偏移 k=5，浏览器实测校准）

用法：
  python opencv_gap.py
  python opencv_gap.py gap_bg.png gap_fullbg.png --slice slice.png
"""
import argparse

import cv2
import numpy as np

DIFF_TH = 120      # 三通道绝对差之和阈值（对齐 gen_wc.find_gap_x：sum(px[x,y]) > 120）
RUN_MIN = 4        # 连续超阈值列数确认
OFFSET_K = 5       # 拼图初始偏移：u = gap_x - 5


def gap_by_diff(bg, fbg):
    """OpenCV 差分法找缺口左边缘 x。bg/fbg 为 uint8 BGR 同尺寸图。"""
    diff = cv2.absdiff(bg, fbg).astype(np.int16)          # 每像素三通道绝对差
    sig = diff.sum(axis=2) > DIFF_TH                      # 显著差异像素掩码
    mask = sig.astype(np.uint8) * 255
    cols = cv2.reduce(mask, 0, cv2.REDUCE_SUM, dtype=cv2.CV_32S)[0]  # 每列显著像素数

    th = max(10, int(cols.max()) // 4)
    run = 0
    for x, c in enumerate(cols):
        if c >= th:
            run += 1
            if run >= RUN_MIN:
                return x - (RUN_MIN - 1)
        else:
            run = 0
    return int(cols.argmax())


def gap_by_template(fbg_gray, slice_path):
    """OpenCV 模板匹配：slice 小图在完整背景上滑动，返回最相似位置 x 与得分。"""
    tpl = cv2.imread(slice_path, cv2.IMREAD_UNCHANGED)
    if tpl is None:
        raise FileNotFoundError(slice_path)
    if tpl.ndim == 3 and tpl.shape[2] == 4:               # 透明 PNG：用 alpha 当 mask
        gray = cv2.cvtColor(tpl[:, :, :3], cv2.COLOR_BGR2GRAY)
        mask = (tpl[:, :, 3] > 0).astype(np.uint8) * 255
        res = cv2.matchTemplate(fbg_gray, gray, cv2.TM_CCORR_NORMED, mask=mask)
    else:
        gray = cv2.cvtColor(tpl, cv2.COLOR_BGR2GRAY) if tpl.ndim == 3 else tpl
        res = cv2.matchTemplate(fbg_gray, gray, cv2.TM_CCOEFF_NORMED)
    _, max_val, _, max_loc = cv2.minMaxLoc(res)
    return int(max_loc[0]), float(max_val)


def find_gap_x(bg_pil, fullbg_pil):
    """接入 wc_try.py 的接口：输入 PIL 图像（已还原），OpenCV 差分定位缺口左边缘 x。"""
    bg = cv2.cvtColor(np.array(bg_pil.convert("RGB")), cv2.COLOR_RGB2BGR)
    fbg = cv2.cvtColor(np.array(fullbg_pil.convert("RGB")), cv2.COLOR_RGB2BGR)
    return gap_by_diff(bg, fbg)


def load_image(path):
    """读图；宽度不是 260 视为乱序原图，用 gen_wc.unscramble 先还原。"""
    img = cv2.imread(path, cv2.IMREAD_COLOR)
    if img is None:
        raise FileNotFoundError(path)
    if img.shape[1] != 260:
        from PIL import Image
        from gen_wc import unscramble
        pil = Image.fromarray(cv2.cvtColor(img, cv2.COLOR_BGR2RGB))
        pil = unscramble(pil)
        img = cv2.cvtColor(np.array(pil), cv2.COLOR_RGB2BGR)
    return img


def main():
    ap = argparse.ArgumentParser(description="OpenCV 找滑块缺口")
    ap.add_argument("bg", nargs="?", default="gap_bg.png")
    ap.add_argument("fullbg", nargs="?", default="gap_fullbg.png")
    ap.add_argument("--slice", dest="slice_path", default=None, help="slice 小图（可选）")
    args = ap.parse_args()

    bg = load_image(args.bg)
    fbg = load_image(args.fullbg)
    print(f"bg={bg.shape[1]}x{bg.shape[0]}  fullbg={fbg.shape[1]}x{fbg.shape[0]}")

    gap_x = gap_by_diff(bg, fbg)
    print(f"[差分法 absdiff+列投影] gap_x={gap_x}  →  u=gap_x-{OFFSET_K}={gap_x - OFFSET_K}")

    if args.slice_path:
        gray = cv2.cvtColor(fbg, cv2.COLOR_BGR2GRAY)
        tx, score = gap_by_template(gray, args.slice_path)
        print(f"[模板匹配 matchTemplate] gap_x={tx} (score={score:.4f})  →  u={tx - OFFSET_K}")

    # 与项目已有 PIL 版对拍
    try:
        from PIL import Image
        from gen_wc import find_gap_x
        pil_gap = find_gap_x(Image.open(args.bg).convert("RGB"),
                             Image.open(args.fullbg).convert("RGB"))
        ok = "一致 ✓" if pil_gap == gap_x else "不一致 ✗"
        print(f"[对照 gen_wc.find_gap_x(PIL)] gap_x={pil_gap}  →  {ok}")
    except Exception as e:
        print("PIL 对拍跳过:", e)


if __name__ == "__main__":
    main()
