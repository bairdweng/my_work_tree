#!/usr/bin/env python3
# [!] 浏览器口径：默认采集一律用豆包内置浏览器(bib)，禁止启动本地 Chrome/任何外部浏览器；本脚本走本地 Chrome 调试实例，仅当用户当次明确要求用本地 Chrome/调试实例/脚本时才可运行。
"""统一抓取入口。站点逻辑全在 sites/<site>.py，这里只管调度。

用法:
    python3 harvest.py --site reddit --preset rc
    python3 harvest.py --site reddit --preset rc --comments --scrolls 8
    python3 harvest.py --site reddit --subs rccars,rcdrift --sorts top
    python3 harvest.py --site reddit --list-subs      # 看自己订阅了哪些板块
    python3 harvest.py --site reddit --sync-subs      # 把订阅写进 subs.json
    python3 harvest.py --site reddit --preset rc --dry-run
"""
import argparse
import importlib
import json
import pathlib
import sys
from datetime import datetime

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import common as C  # noqa: E402
from common import log, Index, RateLimiter, ensure_dirs, make_run_dir  # noqa: E402

SITES_DIR = pathlib.Path(__file__).resolve().parent / "sites"
DETAIL_TOP_N = 15


def load_site(name):
    if not (SITES_DIR / f"{name}.py").exists():
        avail = [p.stem for p in SITES_DIR.glob("*.py") if not p.stem.startswith("_")]
        raise SystemExit(f"[错误] 没有站点适配器 {name}，现有：{', '.join(avail)}")
    sys.path.insert(0, str(SITES_DIR))
    return importlib.import_module(name)


def read_subs_file():
    if C.SUBS_FILE.exists():
        try:
            return json.loads(C.SUBS_FILE.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            return {}
    return {}


def auto_tag(objs):
    """用对象名当任务标签：单个用原名，多个用 第一个-andN。只留安全字符。"""
    def clean(s):
        s = s.strip().lower()
        s = s[len("r/"):] if s.startswith("r/") else s
        return "".join(ch if (ch.isalnum() or ch in "-_") else "-" for ch in s).strip("-") or "task"
    first = clean(objs[0])
    return first if len(objs) == 1 else f"{first}-and{len(objs) - 1}"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--site", default="reddit")
    ap.add_argument("--preset")
    ap.add_argument("--subs", help="逗号分隔，直接指定对象（板块/类目/搜索词）")
    ap.add_argument("--sorts", default="top,new")
    ap.add_argument("--scrolls", type=int, default=8)
    ap.add_argument("--comments", action="store_true", help="额外抓高互动对象的详情")
    ap.add_argument("--details", action="store_true",
                    help="额外抓详情：eBay 取单条已售件数/库存/卖家体量（选品必需）")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--list-subs", action="store_true")
    ap.add_argument("--sync-subs", action="store_true")
    ap.add_argument("--tag", help="任务标签，默认用 preset 名")
    args = ap.parse_args()

    if args.details:
        args.comments = True   # 详情抓取走同一条通道（DETAIL_TOP_N 条）

    site = load_site(args.site)
    ensure_dirs()

    # ---- 订阅相关
    if args.list_subs or args.sync_subs:
        if not hasattr(site, "list_subscribed"):
            raise SystemExit(f"[错误] {args.site} 不支持读取订阅")
        _, page = C.connect()
        subs = site.list_subscribed(page)
        log(f"订阅 {len(subs)} 个：")
        for s in subs:
            log(f"  - {s}")
        if args.sync_subs:
            data = read_subs_file()
            data[args.site] = subs
            C.SUBS_FILE.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
            log(f"\n已写入 {C.SUBS_FILE}")
        return

    # ---- 决定抓什么
    if args.preset:
        if args.preset not in site.PRESETS:
            raise SystemExit(f"[错误] 没有预设 {args.preset}，现有：{', '.join(site.PRESETS)}")
        objs = site.PRESETS[args.preset]
        tag = args.preset
    elif args.subs:
        objs = [s.strip() for s in args.subs.split(",") if s.strip()]
        tag = auto_tag(objs)          # 目录名直接用板块名，避免多个圈子都叫 custom
    else:
        saved = read_subs_file().get(args.site)
        if not saved:
            raise SystemExit("要指定 --preset 或 --subs（或用 --sync-subs 先同步订阅）")
        objs = saved
        tag = "mysubs"
    sorts = [s.strip() for s in args.sorts.split(",") if s.strip()]

    pages = site.plan(objs, sorts)
    today = datetime.now().strftime("%Y-%m-%d")
    base_id = f"{today}_{args.tag or tag}"
    run_id = base_id
    n = 2
    while (C.RUNS / run_id).exists():      # 同一天同名任务不覆盖，自动加序号
        run_id = f"{base_id}-{n}"
        n += 1
    rl = RateLimiter(page_delay=site.PAGE_DELAY, scroll_wait=site.SCROLL_WAIT,
                     max_pages=site.MAX_PAGES)

    log(f"站点: {args.site}｜任务: {run_id}")
    log(f"对象: {', '.join(objs)}")
    log(f"渠道: {', '.join(sorts)}｜每页滚动 {args.scrolls} 次｜详情: {'开' if args.comments else '关'}")
    log(f"计划开页: {len(pages)} 个")

    if args.dry_run:
        for o, s, u in pages:
            log(f"  - {o} / {s}  {u}")
        return

    run_dir = make_run_dir(run_id)
    index = Index()
    log(f"索引已有 {len(index)} 条")

    _, page = C.connect()
    run_seen = set()
    new_records = []
    scanned = 0
    started = C.now_iso()

    for i, (obj, sort, url) in enumerate(pages, 1):
        log(f"\n[{i}/{len(pages)}] {obj} / {sort}")
        rl.before_page()
        items, err = C.open_and_collect(page, url, site.EXTRACT_JS, args.scrolls, rl,
                                        wait_selector=site.WAIT_SELECTOR)
        if err:
            log(f"   {err}")
            rl.after_page()
            continue

        (run_dir / "raw" / f"{obj}_{sort}.json").write_text(
            json.dumps(items, ensure_ascii=False, indent=1), encoding="utf-8")

        added = 0
        for raw in items:
            scanned += 1
            rid = raw.get("id")
            if not rid or rid in run_seen:
                continue
            run_seen.add(rid)
            rec = site.normalize(raw, obj, sort)
            rec["fetched_at"] = C.now_iso()
            if index.add(rec, run_id):
                new_records.append(rec)
                added += 1
        log(f"   读到 {len(items)} 条，新增 {added}")
        rl.after_page()

    # ---- 详情（评论 / 销量等）
    if args.comments and new_records and hasattr(site, "fetch_details"):
        if getattr(site, "SITE", "") == "ebay":
            # eBay 详情要的是「在架商品卖了多少」：在架按关注数排，已售按销量排
            act = sorted([r for r in new_records if r.get("channel") == "active"],
                         key=lambda r: r["extra"].get("watchers", 0), reverse=True)
            sld = sorted([r for r in new_records if r.get("channel") != "active"],
                         key=lambda r: r.get("score", 0), reverse=True)
            hot = (act[:DETAIL_TOP_N * 2 // 3] + sld[:DETAIL_TOP_N // 3])[:DETAIL_TOP_N]
        else:
            hot = sorted(new_records, key=lambda r: r["score"] + r["engagements"] * 3,
                         reverse=True)[:DETAIL_TOP_N]
        rl.max_pages += len(hot)          # 详情页不占列表页配额
        log(f"\n抓详情：{len(hot)} 个高互动条目")
        for i, rec in enumerate(hot, 1):
            rl.before_page()
            site.fetch_details(page, rec)
            log(f"   {i}/{len(hot)} [{rec['score']}] {rec['title'][:55]}")
            rl.after_page()

    # ---- 落库
    with (run_dir / "posts.jsonl").open("w", encoding="utf-8") as f:
        for rec in new_records:
            f.write(json.dumps(rec, ensure_ascii=False) + "\n")
    index.save()

    meta = {
        "run_id": run_id,
        "site": args.site,
        "objects": objs,
        "channels": sorts,
        "scrolls": args.scrolls,
        "details": bool(args.comments),
        "pages_opened": rl.pages,
        "scanned": scanned,
        "new": len(new_records),
        "started": started,
        "finished": C.now_iso(),
    }
    (run_dir / "meta.json").write_text(json.dumps(meta, ensure_ascii=False, indent=1), encoding="utf-8")

    # ---- 线索文档骨架（一次任务一份，后续由 agent 填内容）
    lead_file = run_dir / "线索.md"
    if not lead_file.exists():
        by_source = {}
        for r in new_records:
            by_source[r["source"]] = by_source.get(r["source"], 0) + 1
        dist = " · ".join(f"{k} {v}" for k, v in sorted(by_source.items(), key=lambda x: -x[1]))
        top = sorted(new_records, key=lambda x: x["score"] + x["engagements"] * 3, reverse=True)[:10]
        lines = [
            f"# {run_id} · 线索",
            "",
            f"- 站点：{args.site}",
            f"- 对象：{', '.join(objs)}",
            f"- 渠道：{', '.join(sorts)}｜滚动 {args.scrolls} 次｜详情 {'开' if args.comments else '关'}",
            f"- 扫描 {scanned} 条，新增 {len(new_records)} 条，开页 {rl.pages} 个",
            f"- 分布：{dist or '无新增'}",
            "",
            "## 高分帖子（按分数 + 评论×3 排序，供筛选用）",
            "",
        ]
        for r in top:
            lines.append(f"- [{r['score']}｜{r['engagements']} 评论] {r['title']} — {r['url']}")
        lines += [
            "",
            "## 线索",
            "",
            "<!-- 待分析：每条按 评分 / 需求原话 / 出现情况 / 现状替代 / 建议方向 / 下一步验证 写 -->",
            "",
            "## 本批方法问题",
            "",
            "<!-- 样本结构、抓取是否失效、阈值是否合理 -->",
            "",
        ]
        lead_file.write_text("\n".join(lines), encoding="utf-8")

    log("\n===== 本轮结果 =====")
    log(f"扫描 {scanned}｜新增 {len(new_records)}｜开页 {rl.pages}")
    log(f"任务目录: {run_dir}")
    log(f"线索文档: {lead_file}")
    log(f"索引总量: {len(index)}")
    if new_records:
        log("\n本轮最高分 8 条：")
        for r in sorted(new_records, key=lambda x: x["score"], reverse=True)[:8]:
            log(f"   [{r['score']:>5}] {r['source']:<14} {r['title'][:60]}")


if __name__ == "__main__":
    main()