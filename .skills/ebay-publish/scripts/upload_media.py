#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""把本地图片直传到 eBay Picture Services（EPS），拿 i.ebayimg.com 永久地址。

用法：
  python3 scripts/upload_media.py 图片1.png 图片2.png ...
  python3 scripts/upload_media.py images/watermarked/*.png
  python3 scripts/upload_media.py --json images/watermarked/*.png

输出每行一张图的 EPS URL，可直接喂给 `publish.py images <sku> <url...>`。

背景（2026-12 实测）：
  - Trading API 的 UploadSiteHostedPictures 已 410；
  - 但官方 Media API 可用：POST https://apim.ebay.com/commerce/media/v1_beta/image/create_image_from_file
    OAuth scope 走 sell.inventory，返回 i.ebayimg.com 地址；
  - 上传后 30 天内没被 listing 用到会被回收，所以传完要尽快挂到 listing 上；
  - 绝不要再用临时图床（doubaocdn / 任何带过期时间的短链）当商品图，
    eBay 不会替你转存，短链一过期前台就全裂。
"""
import importlib.util
import json
import os
import sys
import uuid
import urllib.error
import urllib.request

MEDIA_URL = "https://apim.ebay.com/commerce/media/v1_beta/image/create_image_from_file"
CT = {".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg",
      ".webp": "image/webp", ".gif": "image/gif", ".bmp": "image/bmp"}


def load_ebay():
    here = os.path.dirname(os.path.abspath(__file__))
    cands = [
        os.path.join(here, "..", "..", "ebay-api", "scripts", "ebay.py"),
        os.path.expanduser("~/Desktop/my_work_tree/.skills/ebay-api/scripts/ebay.py"),
    ]
    for p in cands:
        if os.path.exists(p):
            spec = importlib.util.spec_from_file_location("eb", p)
            m = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(m)
            return m
    raise SystemExit("找不到 ebay-api/scripts/ebay.py")


def upload(path, token):
    name = os.path.basename(path)
    ext = os.path.splitext(name)[1].lower()
    ctype = CT.get(ext, "application/octet-stream")
    data = open(path, "rb").read()
    boundary = "----ebaymedia" + uuid.uuid4().hex
    body = (
        f'--{boundary}\r\n'
        f'Content-Disposition: form-data; name="image"; filename="{name}"\r\n'
        f'Content-Type: {ctype}\r\n\r\n'
    ).encode() + data + f"\r\n--{boundary}--\r\n".encode()
    req = urllib.request.Request(MEDIA_URL, data=body, method="POST")
    req.add_header("Authorization", "Bearer " + token)
    req.add_header("Content-Type", f"multipart/form-data; boundary={boundary}")
    with urllib.request.urlopen(req, timeout=120) as r:
        return json.loads(r.read().decode())


def main(argv):
    as_json = "--json" in argv
    files = [a for a in argv if not a.startswith("--")]
    if not files:
        raise SystemExit(__doc__)
    eb = load_ebay()
    token = eb.user_token()
    out, fail = [], 0
    for f in files:
        if not os.path.exists(f):
            print(f"跳过（不存在）：{f}", file=sys.stderr)
            fail += 1
            continue
        try:
            r = upload(f, token)
            row = {"file": f, "imageUrl": r.get("imageUrl"),
                   "expirationDate": r.get("expirationDate")}
            out.append(row)
            if not as_json:
                print(row["imageUrl"], flush=True)
        except urllib.error.HTTPError as e:
            print(f"失败 {f}: HTTP {e.code} {e.read().decode()[:200]}", file=sys.stderr)
            fail += 1
    if as_json:
        print(json.dumps(out, ensure_ascii=False, indent=1))
    if fail:
        sys.exit(1)


if __name__ == "__main__":
    main(sys.argv[1:])
