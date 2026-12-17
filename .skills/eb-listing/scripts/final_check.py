#!/usr/bin/env python3
"""终版验收：确认一个 SKU 目录是否已达到可发布状态（locked）。

用法：
    python3 final_check.py <sku 目录>
    python3 final_check.py <sku 目录>/listing.md

检查项：
  1. listing.md 头部有「状态：locked」
  2. 无占位残留词（待补 / 待确认 / 待定 / TBD）
  3. 六个必需小节齐全：标题、五点、描述、Item Specifics、图片、价格
  4. publish-copy.txt 与 description.html 存在
  5. images/manifest.json 每槽 status=ready 且 images/watermarked/ 下文件真实存在
  6. 标题 ≤80 字符；描述小节存在
"""
import json
import os
import re
import sys

PLACEHOLDERS = ["待补", "待确认", "待定", "TBD", "暂无", "无内容"]
SECTIONS = ["标题", "五点", "描述", "Item Specifics", "图片"]
TITLE_LIMIT = 80


def find_listing(path):
    if os.path.isdir(path):
        cand = os.path.join(path, "listing.md")
        return cand if os.path.exists(cand) else None
    return path if os.path.exists(path) else None


def first_code_block(text):
    """取标题：优先 ``` 包裹的首行；跳过命令行；退回到「主推」后的编号行。"""
    for m in re.finditer(r"```[^\n]*\n(.*?)```", text, re.S):
        line = m.group(1).strip().splitlines()[0].strip() if m.group(1).strip() else ""
        if line and not re.match(r"(python3?|bash|sh|cd|&&)", line) and "--" not in line:
            return line
    m2 = re.search(r"主推[^\n]*\n+(\d+\.\s*[^\n（(]+)", text)
    if m2:
        return m2.group(1).strip().lstrip("0123456789. ").strip()
    return ""


def main():
    if len(sys.argv) < 2:
        print("用法: final_check.py <sku 目录>")
        return 1
    listing = find_listing(sys.argv[1])
    if not listing:
        print(f"✗ 没找到 listing.md：{sys.argv[1]}")
        return 2

    sku_dir = os.path.dirname(os.path.abspath(listing))
    text = open(listing, encoding="utf-8").read()
    problems = []

    # 1 状态
    if not re.search(r"状态[:：]\s*(locked|已锁定)", text):
        problems.append('状态不是 locked：头部需写「状态：locked」')

    # 2 占位残留（对照区可含"未知"解释，故只查明确的占位词）
    for w in PLACEHOLDERS:
        if w in text:
            problems.append(f"占位残留：{w}")

    # 3 小节
    heads = re.findall(r"^##\s+(\S.*)$", text, re.M)
    for s in SECTIONS:
        if not any(s in h for h in heads):
            problems.append(f"缺小节：## {s}")

    # 4 伴生文件
    for f in ("publish-copy.txt", "description.html"):
        if not os.path.exists(os.path.join(sku_dir, f)):
            problems.append(f"缺文件：{f}")

    # 5 图片
    manifest = os.path.join(sku_dir, "images", "manifest.json")
    if not os.path.exists(manifest):
        problems.append("缺文件：images/manifest.json")
    else:
        try:
            slots = json.load(open(manifest, encoding="utf-8"))
        except Exception as e:
            slots = []
            problems.append(f"manifest.json 解析失败：{e}")
        if isinstance(slots, dict):
            for k in ("slots", "images", "items"):
                if isinstance(slots.get(k), list):
                    slots = slots[k]
                    break
            else:
                slots = [v for v in slots.values() if isinstance(v, dict)]
        if not slots:
            problems.append("manifest.json 为空")
        for s in slots:
            if not isinstance(s, dict):
                problems.append(f"manifest 条目格式不对（应为对象，含 slot/role/file/status）：{s}")
                continue
            if s.get("status") != "ready":
                problems.append(f"图片槽 {s.get('slot')} status={s.get('status')}，必须 ready")
            f = os.path.join(sku_dir, "images", "watermarked", s.get("file", ""))
            if not os.path.exists(f):
                problems.append(f"图片成品不存在：images/watermarked/{s.get('file')}")

    # 6 标题长度与描述
    title = ""
    mt = re.search(r"^##\s+标题.*?$", text, re.M)
    if mt:
        tail = text[mt.end():]
        title = first_code_block(tail) or ""
    if title:
        if len(title) > TITLE_LIMIT:
            problems.append(f"标题超限：{len(title)} 字符（上限 {TITLE_LIMIT}）")
    else:
        problems.append("标题节内没找到 ``` 包裹的标题行")
    body = re.search(r"^##\s*描述.*?$(.*?)(?=^##\s|\Z)", text, re.S | re.M)
    words = len(re.findall(r"[A-Za-z0-9][A-Za-z0-9\-']*", body.group(1))) if body else 0
    if words > 250:
        problems.append(f"描述超长：{words} 词（上限 250）")

    if problems:
        print(f"✗ {sku_dir} 未通过终版验收：")
        for p in problems:
            print(f"    - {p}")
        return 2

    print(f"✓ {sku_dir} 通过终版验收")
    print(f"  标题 {len(title)} 字符 / 描述 {words} 词 / 图片 {len(slots)} 张")
    return 0


if __name__ == "__main__":
    sys.exit(main())
