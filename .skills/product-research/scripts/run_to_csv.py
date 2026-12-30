#!/usr/bin/env python3
"""把一次 run 的 posts.jsonl 导出成 Excel 直开的 CSV。

用法:
    PY=~/.reddit-harness/venv/bin/python
    $PY .skills/product-research/scripts/run_to_csv.py 2026-12-11_xhs-test
    $PY .skills/product-research/scripts/run_to_csv.py --site xhs        # 最近一次 xhs 任务

小红书宽表列（卡片级 + 详情级合并，缺的留空）：
    note_id, 标题, 作者, 发布时间, 编辑时间, 点赞, 收藏, 评论, 分享,
    页面时间文案, 图片数, 属地, 标签, 正文, 笔记类型, 关键词, 链接
"""
import csv
import json
import pathlib
import sys

HERE = pathlib.Path(__file__).resolve().parent
RUNS = HERE.parent.parent.parent / "data" / "product-research" / "runs"

XHS_COLUMNS = ["note_id", "标题", "作者", "发布时间", "编辑时间", "点赞", "收藏", "评论", "分享",
               "页面时间文案", "图片数", "属地", "标签", "正文", "笔记类型", "关键词", "链接"]


def pick_run(run_id, site):
    if run_id:
        d = RUNS / run_id
        if not d.exists():
            sys.exit(f"[错误] 没有这个任务目录：{d}")
        return d
    cands = sorted([p for p in RUNS.iterdir() if p.is_dir()], key=lambda p: p.stat().st_mtime, reverse=True)
    for d in cands:
        meta = d / "meta.json"
        if meta.exists():
            try:
                if json.loads(meta.read_text(encoding="utf-8")).get("site") == site:
                    return d
            except json.JSONDecodeError:
                continue
    sys.exit(f"[错误] 找不到 site={site} 的任务目录")


def xhs_rows(recs):
    rows = []
    for r in recs:
        e = r.get("extra") or {}
        rows.append({
            "note_id": r["id"].split(":", 1)[-1],
            "标题": e.get("title") or r.get("title", ""),
            "作者": e.get("author", ""),
            "发布时间": e.get("publish_at", ""),
            "编辑时间": e.get("updated_at", ""),
            "点赞": e.get("likes", r.get("score", "")),
            "收藏": e.get("collects", ""),
            "评论": e.get("comments", ""),
            "分享": e.get("shares", ""),
            "页面时间文案": r.get("created", ""),
            "图片数": e.get("images", ""),
            "属地": e.get("ip_location", ""),
            "标签": " ".join(f"#{t}" for t in e.get("tags", []) or []),
            "正文": (e.get("desc") or "").replace("\n", " "),
            "笔记类型": e.get("note_type", ""),
            "关键词": r.get("source", ""),
            "链接": r.get("url", ""),
        })
    return rows


def generic_rows(recs):
    rows = []
    for r in recs:
        rows.append({
            "id": r["id"], "source": r.get("source", ""), "channel": r.get("channel", ""),
            "title": r.get("title", ""), "score": r.get("score", ""),
            "engagements": r.get("engagements", ""), "created": r.get("created", ""),
            "url": r.get("url", ""), "extra": json.dumps(r.get("extra") or {}, ensure_ascii=False),
        })
    return rows


def main():
    args = [a for a in sys.argv[1:]]
    site = "xhs"
    if "--site" in args:
        i = args.index("--site")
        site = args[i + 1]
        del args[i:i + 2]
    run_id = args[0] if args else None
    d = pick_run(run_id, site)
    src = d / "posts.jsonl"
    if not src.exists():
        sys.exit(f"[错误] 没有 posts.jsonl：{src}")
    recs = [json.loads(line) for line in src.read_text(encoding="utf-8").splitlines() if line.strip()]
    rows = xhs_rows(recs) if site == "xhs" else generic_rows(recs)
    if not rows:
        sys.exit("[错误] posts.jsonl 是空的")
    out = d / ("笔记.csv" if site == "xhs" else "数据.csv")
    cols = XHS_COLUMNS if site == "xhs" else list(rows[0].keys())
    with out.open("w", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, fieldnames=cols, extrasaction="ignore")
        w.writeheader()
        w.writerows(rows)
    print(f"{len(rows)} 行 → {out}")


if __name__ == "__main__":
    main()
