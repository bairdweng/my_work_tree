#!/usr/bin/env python3
"""把带 alpha 的设计图合成到壳样机上，出商品图。

透明区显示壳本身的颜色（UV 打印就是这样），这是判断真实遮挡的唯一方式。

用法：
  python3 compose_mock.py --design design.png --case case.png --out mock.jpg \
      --protect 330,150,1400,1340
"""
import argparse

import numpy as np
from PIL import Image


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--design", required=True, help="带透明通道的设计 PNG")
    ap.add_argument("--case", required=True, help="壳样机 PNG/JPG（满画布）")
    ap.add_argument("--out", required=True)
    ap.add_argument("--protect", default="", help="摄像头模块区 x0,y0,x1,y1，该区原样保留样机像素")
    ap.add_argument("--shade-min", type=float, default=0.55)
    ap.add_argument("--shade-max", type=float, default=1.15)
    ap.add_argument("--scale", type=int, default=0, help="输出宽度，0 表示原尺寸")
    args = ap.parse_args()

    design = Image.open(args.design).convert("RGBA")
    case = Image.open(args.case).convert("RGB").resize(design.size)

    c = np.asarray(case).astype(np.float32)
    d = np.asarray(design).astype(np.float32)
    rgb, alpha = d[:, :, :3], d[:, :, 3:4] / 255.0

    lum = c.mean(axis=2)
    ref = np.median(lum[lum > 30]) if (lum > 30).any() else 128
    shade = np.clip(lum / ref, args.shade_min, args.shade_max)[:, :, None]

    out = c * (1 - alpha) + np.clip(rgb * shade, 0, 255) * alpha

    if args.protect:
        x0, y0, x1, y1 = [int(v) for v in args.protect.split(",")]
        out[y0:y1, x0:x1] = c[y0:y1, x0:x1]

    img = Image.fromarray(out.astype(np.uint8))
    if args.scale:
        h = round(img.height * args.scale / img.width)
        img = img.resize((args.scale, h), Image.LANCZOS)
    img.save(args.out, quality=93)
    print(f"-> {args.out} {img.size}")


if __name__ == "__main__":
    main()
