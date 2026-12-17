#!/usr/bin/env python3
"""手机壳图案切图：把素材切成带 alpha 的 PNG。

ridge   — 风景图切天空：沿山脊轮廓把顶部切掉，脊线以下保留（不透明）
subject — 纯色底/白底图抠主体
none    — 不处理，只转 RGBA

用法：
  python3 cut_subject.py --src in.jpg --out cut.png --mode ridge
  python3 cut_subject.py --src in.jpg --out cut.png --mode subject --tol 26
"""
import argparse
from collections import deque

import numpy as np
from PIL import Image, ImageFilter


def _median(arr, k):
    pad = k // 2
    p = np.pad(arr, pad, mode="edge")
    return np.array([int(np.median(p[i:i + k])) for i in range(len(arr))])


def ridge_cut(im, grad_thr=6.0, feather=2.5, work=3):
    """切天空：返回 alpha (uint8 HxW)。"""
    w0, h0 = im.size
    small = im.resize((max(1, w0 // work), max(1, h0 // work)), Image.LANCZOS)
    a = np.asarray(small).astype(np.float32)
    h, w, _ = a.shape

    g = np.asarray(Image.fromarray(a.mean(axis=2).astype(np.uint8))
                   .filter(ImageFilter.GaussianBlur(1.2))).astype(np.float32)
    grad = (np.abs(np.diff(g, axis=1, prepend=g[:, :1]))
            + np.abs(np.diff(g, axis=0, prepend=g[:1, :])))

    r, gg, b = a[:, :, 0], a[:, :, 1], a[:, :, 2]
    # 天空：够亮、偏紫/蓝、绿色分量最低（适配日出日落的紫红天）
    color_ok = (r < 190) & (r > 30) & (b > 50) & (gg < r + 8) & (gg < b + 20)
    smooth = (grad < grad_thr) & color_ok

    visited = np.zeros((h, w), dtype=bool)
    dq = deque()
    for x in range(w):
        if smooth[0, x]:
            visited[0, x] = True
            dq.append((0, x))
    while dq:
        y, x = dq.popleft()
        for dy, dx in ((1, 0), (-1, 0), (0, 1), (0, -1)):
            ny, nx = y + dy, x + dx
            if 0 <= ny < h and 0 <= nx < w and not visited[ny, nx] and smooth[ny, nx]:
                visited[ny, nx] = True
                dq.append((ny, nx))
    sky = visited

    # 每列脊线 = 该列最下方天空像素之下（能穿过天空内部的空洞）
    ridge = np.zeros(w, dtype=np.int32)
    for x in range(w):
        ys = np.where(sky[:, x])[0]
        ridge[x] = int(ys.max()) + 1 if ys.size else 0

    ridge = _median(_median(ridge, 7), 7)
    ridge = np.maximum(ridge, _median(ridge, 15) - 4)
    for _ in range(5):  # 剔除突起方块
        nxt = ridge.copy()
        for x in range(w):
            lo, hi = max(0, x - 26), min(w, x + 27)
            ref = int(np.median(ridge[lo:hi]))
            if ridge[x] < ref - 10:
                nxt[x] = ref
        ridge = _median(nxt, 5)

    alpha_small = np.zeros((h, w), dtype=np.uint8)
    for x in range(w):
        alpha_small[int(ridge[x]):, x] = 255
    am = (Image.fromarray(alpha_small).resize((w0, h0), Image.BILINEAR)
          .filter(ImageFilter.GaussianBlur(feather)))
    return np.asarray(am)


def subject_cut(im, tol=26, feather=1.5, work=2):
    """抠主体：以边框底色为背景做连通生长。返回 alpha。"""
    w0, h0 = im.size
    small = im.resize((max(1, w0 // work), max(1, h0 // work)), Image.LANCZOS)
    a = np.asarray(small).astype(np.float32)
    h, w, _ = a.shape
    border = np.concatenate([a[0], a[-1], a[:, 0], a[:, -1]]).reshape(-1, 3)
    bg = np.median(border, axis=0)
    dist = np.abs(a - bg).sum(axis=2)
    candidate = dist < tol * 3

    visited = np.zeros((h, w), dtype=bool)
    dq = deque()
    for x in range(w):
        for y in (0, h - 1):
            if candidate[y, x] and not visited[y, x]:
                visited[y, x] = True
                dq.append((y, x))
    for y in range(h):
        for x in (0, w - 1):
            if candidate[y, x] and not visited[y, x]:
                visited[y, x] = True
                dq.append((y, x))
    while dq:
        y, x = dq.popleft()
        for dy, dx in ((1, 0), (-1, 0), (0, 1), (0, -1)):
            ny, nx = y + dy, x + dx
            if 0 <= ny < h and 0 <= nx < w and not visited[ny, nx] and candidate[ny, nx]:
                visited[ny, nx] = True
                dq.append((ny, nx))

    alpha_small = np.where(visited, 0, 255).astype(np.uint8)
    am = (Image.fromarray(alpha_small).resize((w0, h0), Image.BILINEAR)
          .filter(ImageFilter.GaussianBlur(feather)))
    return np.asarray(am)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--src", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--mode", default="ridge", choices=["ridge", "subject", "none"])
    ap.add_argument("--tol", type=float, default=26, help="subject 模式的底色容差")
    ap.add_argument("--grad", type=float, default=6.0, help="ridge 模式的平滑阈值，纹理多可调大")
    ap.add_argument("--feather", type=float, default=None, help="边缘羽化像素")
    args = ap.parse_args()

    im = Image.open(args.src).convert("RGB")
    if args.mode == "none":
        im.convert("RGBA").save(args.out)
    elif args.mode == "ridge":
        alpha = ridge_cut(im, grad_thr=args.grad,
                          feather=2.5 if args.feather is None else args.feather)
        out = im.convert("RGBA")
        out.putalpha(Image.fromarray(alpha))
        out.save(args.out)
    else:
        alpha = subject_cut(im, tol=args.tol,
                            feather=1.5 if args.feather is None else args.feather)
        out = im.convert("RGBA")
        out.putalpha(Image.fromarray(alpha))
        out.save(args.out)
    print(f"{args.mode} -> {args.out} {im.size}")


if __name__ == "__main__":
    main()
