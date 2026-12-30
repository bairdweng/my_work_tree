#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# [!] 浏览器口径：默认采集一律用豆包内置浏览器(bib)，禁止启动本地 Chrome/任何外部浏览器；本脚本走本地 Chrome 调试实例，仅当用户当次明确要求用本地 Chrome/调试实例/脚本时才可运行。
"""小红书笔记采集（只采集，不分析）

依赖：带调试端口的 Chrome（127.0.0.1:9222），且该 Chrome 里已登录小红书。
     起浏览器：bash .skills/product-research/scripts/start.sh --skip-setup
     解释器：~/.reddit-harness/venv/bin/python（playwright）

子命令：
  search "<关键词>" [--pages N] [--tag 名字]     只抓搜索页卡片（快，1 页约 20-24 条）
  detail <note_id 或完整链接>                   抓单篇详情（赞/藏/评/正文/标签/发布时间/属地）
  harvest "<关键词>" [--pages N] [--details N]  卡片 + 详情一条龙，落 JSONL/CSV
  open                                          确保浏览器里有一个小红书标签页

字段口径（两级，缺什么在 SKILL.md 里写明）：
  卡片级：note_id / title / author / like_text / publish_text / href
  详情级：title / desc / author / publish_time / ip_location /
          liked_count / collected_count / comment_count / tags / images_count

数据目录：<仓库>/data/xhs/runs/<YYYY-MM-DD>_<tag>/
  cards.jsonl  notes.jsonl  笔记.csv  meta.json
"""
import argparse
import csv
import datetime as dt
import json
import os
import random
import re
import sys
import time
import urllib.parse

CDP = os.environ.get("XHS_CDP", "http://127.0.0.1:9222")
HOME_URL = "https://www.xiaohongshu.com/explore"

# ---------- 页面侧 JS ----------
JS_CARDS = r"""
() => [...document.querySelectorAll('section.note-item')].map(el => {
  const q = s => { const e = el.querySelector(s); return e ? (e.innerText || '').trim() : null; };
  const a = el.querySelector('a.cover') || el.querySelector('a[href*="/search_result/"]') || el.querySelector('a[href*="/explore/"]');
  const img = el.querySelector('img');
  return {
    note_id: el.dataset.noteId || null,
    title: q('.footer .title') || q('.title'),
    author: q('.author .name') || q('.author-wrapper .name') || q('.name'),
    like_text: q('.like-wrapper .count') || q('.count'),
    publish_text: q('.footer .time') || q('.time'),
    href: a ? a.getAttribute('href') : null,
    cover: img ? (img.currentSrc || img.src) : null
  };
})
"""

JS_DETAIL = r"""
(noteId) => {
  const s = window.__INITIAL_STATE__;
  const pick = (obj) => {
    if (!obj) return null;
    const n = obj.note || obj;
    const it = n.interactInfo || {};
    return {
      title: n.title || null,
      desc: n.desc || null,
      author: (n.user && n.user.nickname) || null,
      author_id: (n.user && n.user.userId) || null,
      note_type: n.type || null,
      publish_time: n.time || null,
      last_update_time: n.lastUpdateTime || null,
      ip_location: n.ipLocation || null,
      liked_count: it.likedCount,
      collected_count: it.collectedCount,
      comment_count: it.commentCount,
      share_count: it.shareCount,
      tags: (n.tagList || []).map(t => t.name),
      images_count: (n.imageList || []).length,
      video: n.video ? (n.video.media && n.video.media.stream && n.video.media.stream.h264 && n.video.media.stream.h264[0] ? n.video.media.stream.h264[0].masterUrl : null) : null
    };
  };
  if (s && s.note && s.note.noteDetailMap) {
    const map = s.note.noteDetailMap;
    const key = noteId && map[noteId] ? noteId : Object.keys(map)[0];
    if (key) {
      const d = pick(map[key]);
      if (d) { d._from = 'state'; d._note_key = key; return d; }
    }
  }
  // 兜底：走 DOM
  const q = sel => { const e = document.querySelector(sel); return e ? (e.innerText || '').trim() : null; };
  const t = q('#detail-title') || q('.note-content .title');
  if (!t) return null;
  const bar = document.querySelector('.interact-container') || document.querySelector('.engage-bar');
  const cnt = bar ? [...bar.querySelectorAll('.count')].map(e => (e.innerText || '').trim()) : [];
  return {
    title: t,
    desc: q('#detail-desc') || q('.note-content .desc'),
    author: q('.author-container .username') || q('.username'),
    author_id: null,
    note_type: null,
    publish_time: null,
    ip_location: null,
    liked_count: cnt[0] || null,
    collected_count: cnt[1] || null,
    comment_count: cnt[2] || null,
    share_count: cnt[3] || null,
    tags: [...document.querySelectorAll('.note-text a.tag, a.tag')].map(e => (e.innerText || '').trim()).filter(Boolean),
    images_count: document.querySelectorAll('.swiper-slide img, .note-slider img').length,
    video: null,
    _from: 'dom',
    _note_key: null
  };
}
"""


# ---------- 工具 ----------
def log(*a):
    print(*a, flush=True)


def parse_count(v):
    """'1.2万' -> 12000, '10万+' -> 100000, '367' -> 367, '' -> None"""
    if v is None:
        return None
    s = str(v).strip().replace("+", "").replace(",", "")
    if not s:
        return None
    m = re.match(r"^([\d.]+)\s*万$", s)
    if m:
        return int(float(m.group(1)) * 10000)
    try:
        return int(float(s))
    except ValueError:
        return None


def ts_to_iso(ms):
    try:
        return dt.datetime.fromtimestamp(int(ms) / 1000).strftime("%Y-%m-%d %H:%M")
    except Exception:
        return None


def repo_root():
    p = os.getcwd()
    for _ in range(6):
        if os.path.isdir(os.path.join(p, "data")) and os.path.exists(os.path.join(p, "sync.sh")):
            return p
        if os.path.isdir(os.path.join(p, ".skills")):
            return p
        p = os.path.dirname(p) or "/"
    return os.path.expanduser("~/Desktop/my_work_tree")


def slug(s):
    s = re.sub(r"[^\w\u4e00-\u9fa5]+", "-", s).strip("-")
    return s[:24] or "xhs"


class Browser:
    def __init__(self):
        try:
            from playwright.sync_api import sync_playwright
        except ImportError:
            sys.exit("缺少 playwright。用 ~/.reddit-harness/venv/bin/python 运行本脚本。")
        self.pw = sync_playwright().start()
        try:
            self.b = self.pw.chromium.connect_over_cdp(CDP)
        except Exception as e:
            sys.exit(f"连不上调试浏览器 {CDP}：{e}\n"
                     "先起浏览器：bash .skills/product-research/scripts/start.sh --skip-setup")
        self.ctx = self.b.contexts[0] if self.b.contexts else self.b.new_context()
        self.pg = self._find_page()

    def _find_page(self):
        for pg in self.ctx.pages:
            if "xiaohongshu.com" in pg.url:
                return pg
        pg = self.ctx.new_page()
        pg.goto(HOME_URL, wait_until="domcontentloaded", timeout=60000)
        return pg

    def goto(self, url, wait=4000):
        self.pg.goto(url, wait_until="domcontentloaded", timeout=60000)
        self.pg.wait_for_timeout(wait)
        self.guard()

    def guard(self):
        url = self.pg.url
        if "signin" in url or "/login" in url:
            sys.exit("小红书登录态失效，请在浏览器窗口里重新登录后再跑。")
        body = self.pg.evaluate("document.body ? document.body.innerText.slice(0,300) : ''") or ""
        if "验证" in body and len(body) < 120:
            sys.exit("疑似触发安全验证，请在浏览器里手动过一下验证再跑。")

    def scroll(self, times=4, delay=(2.2, 3.6)):
        for _ in range(times):
            self.pg.mouse.wheel(0, 2000)
            self.pg.wait_for_timeout(int(random.uniform(*delay) * 1000))

    def close(self):
        try:
            self.pw.stop()
        except Exception:
            pass


def search_url(kw):
    """小红书搜索页的 keyword 需要双重 URL 编码。"""
    enc = urllib.parse.quote(urllib.parse.quote(kw, safe=""), safe="")
    return f"https://www.xiaohongshu.com/search_result?keyword={enc}&source=web_explore_feed"


def do_search(br, kw, pages=1):
    br.goto(search_url(kw), wait=5000)
    seen, rows = set(), []
    for i in range(pages):
        if i:
            br.scroll(times=4)
        cards = br.pg.evaluate(JS_CARDS) or []
        for c in cards:
            nid = c.get("note_id")
            if not nid or nid in seen:
                continue
            seen.add(nid)
            c["keyword"] = kw
            c["like_count"] = parse_count(c.get("like_text"))
            rows.append(c)
        log(f"  第 {i + 1} 页累计 {len(rows)} 条")
    if not rows:
        br.guard()
        sys.exit("没抓到卡片：可能关键词没结果、页面结构变了，或需要先手动搜索一次。")
    return rows


def resolve_href(href, tag):
    if not href:
        return None
    if href.startswith("http"):
        return href
    return "https://www.xiaohongshu.com" + (href if href.startswith("/") else "/" + href)


def find_href_in_runs(note_id):
    """裸 note_id 没有 xsec_token 打不开，回最近的 runs 里找带 token 的链接。"""
    root = os.path.join(repo_root(), "data", "xhs", "runs")
    if not os.path.isdir(root):
        return None
    for d in sorted(os.listdir(root), reverse=True):
        f = os.path.join(root, d, "cards.jsonl")
        if not os.path.exists(f):
            continue
        for line in open(f, encoding="utf-8"):
            try:
                c = json.loads(line)
            except Exception:
                continue
            if c.get("note_id") == note_id and c.get("href"):
                return c["href"]
    return None


def do_detail(br, href, note_id=None):
    if href and not href.startswith("http") and "/" not in href:
        note_id = note_id or href
        href = find_href_in_runs(note_id)
        if not href:
            sys.exit(f"没有 {note_id} 的 xsec_token 链接，先跑 search/harvest 拿到卡片，或直接传完整链接。")
    br.goto(resolve_href(href, note_id), wait=4500)
    d = br.pg.evaluate(JS_DETAIL, note_id)
    if not d:
        return None
    d["note_id"] = note_id
    d["url"] = br.pg.url.split("?")[0]
    d["publish_time_iso"] = ts_to_iso(d.get("publish_time"))
    d["last_update_time_iso"] = ts_to_iso(d.get("last_update_time"))
    for k in ("liked_count", "collected_count", "comment_count", "share_count"):
        d[k + "_num"] = parse_count(d.get(k))
    return d


# ---------- 输出 ----------
def make_run_dir(kw, tag):
    root = os.path.join(repo_root(), "data", "xhs", "runs")
    name = f"{dt.date.today().isoformat()}_{slug(tag or kw)}"
    path = os.path.join(root, name)
    i = 2
    while os.path.exists(path):
        path = os.path.join(root, f"{name}-{i}")
        i += 1
    os.makedirs(path, exist_ok=True)
    return path


CSV_FIELDS = ["note_id", "title", "author", "publish_text", "like_text", "like_count",
              "publish_time_iso", "ip_location", "liked_count_num", "collected_count_num",
              "comment_count_num", "share_count_num", "tags", "images_count",
              "keyword", "note_type", "url"]


def write_csv(path, rows):
    with open(path, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, fieldnames=CSV_FIELDS, extrasaction="ignore")
        w.writeheader()
        for r in rows:
            r = dict(r)
            if isinstance(r.get("tags"), list):
                r["tags"] = " ".join(f"#{t}" for t in r["tags"])
            w.writerow(r)


# ---------- 子命令 ----------
def cmd_open(args):
    br = Browser()
    br.goto(HOME_URL, wait=3000)
    log("已就绪：", br.pg.url)
    br.pg.bring_to_front()
    br.close()


def cmd_search(args):
    br = Browser()
    rows = do_search(br, args.keyword, args.pages)
    out = make_run_dir(args.keyword, args.tag)
    with open(os.path.join(out, "cards.jsonl"), "w", encoding="utf-8") as f:
        for r in rows:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    write_csv(os.path.join(out, "笔记.csv"), rows)
    json.dump({"keyword": args.keyword, "pages": args.pages, "cards": len(rows),
               "mode": "search-only", "time": dt.datetime.now().isoformat(timespec="seconds")},
              open(os.path.join(out, "meta.json"), "w"), ensure_ascii=False, indent=1)
    log(f"完成：{len(rows)} 条 → {out}")
    br.close()


def cmd_detail(args):
    br = Browser()
    d = do_detail(br, args.target, args.note_id)
    if not d:
        sys.exit("详情没解析到，页面结构可能变了；先手动打开那条笔记确认能显示。")
    print(json.dumps(d, ensure_ascii=False, indent=1))
    br.close()


def cmd_harvest(args):
    br = Browser()
    log(f"[1/2] 搜索「{args.keyword}」，{args.pages} 页")
    cards = do_search(br, args.keyword, args.pages)
    out = make_run_dir(args.keyword, args.tag)
    with open(os.path.join(out, "cards.jsonl"), "w", encoding="utf-8") as f:
        for r in cards:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")

    notes = []
    if args.details > 0:
        # 默认按点赞降序取前 N，保证详情花在爆款上
        ranked = sorted(cards, key=lambda c: (c.get("like_count") or 0), reverse=True)
        picked = ranked[: args.details]
        log(f"[2/2] 抓详情 {len(picked)} 条（每条间隔 4–7 秒）")
        for i, c in enumerate(picked, 1):
            try:
                d = do_detail(br, c.get("href"), c.get("note_id"))
            except SystemExit:
                raise
            except Exception as e:
                log(f"  {i}. 失败 {c.get('note_id')}: {e}")
                d = None
            if d:
                d["keyword"] = args.keyword
                d["card_like_text"] = c.get("like_text")
                notes.append(d)
                log(f"  {i}. 赞{d.get('liked_count')} 藏{d.get('collected_count')} 评{d.get('comment_count')} | {(d.get('title') or '')[:26]}")
            time.sleep(random.uniform(4, 7))
        with open(os.path.join(out, "notes.jsonl"), "w", encoding="utf-8") as f:
            for n in notes:
                f.write(json.dumps(n, ensure_ascii=False) + "\n")

    merged = {c["note_id"]: dict(c) for c in cards}
    for n in notes:
        if n.get("note_id") in merged:
            merged[n["note_id"]].update({k: v for k, v in n.items() if v is not None})
    rows = list(merged.values())
    write_csv(os.path.join(out, "笔记.csv"), rows)
    json.dump({"keyword": args.keyword, "pages": args.pages, "cards": len(cards),
               "details": len(notes), "time": dt.datetime.now().isoformat(timespec="seconds")},
              open(os.path.join(out, "meta.json"), "w"), ensure_ascii=False, indent=1)
    log(f"完成：卡片 {len(cards)} 条，详情 {len(notes)} 条 → {out}")
    br.close()


def main():
    ap = argparse.ArgumentParser(description="小红书笔记采集（只采集不分析）")
    sub = ap.add_subparsers(dest="cmd", required=True)

    sub.add_parser("open", help="确保浏览器里有小红书标签页")

    p = sub.add_parser("search", help="只抓搜索页卡片")
    p.add_argument("keyword")
    p.add_argument("--pages", type=int, default=1)
    p.add_argument("--tag", default=None)

    p = sub.add_parser("detail", help="抓单篇详情")
    p.add_argument("target", help="note_id 或完整链接")
    p.add_argument("--note-id", dest="note_id", default=None)

    p = sub.add_parser("harvest", help="卡片 + 详情，落 JSONL/CSV")
    p.add_argument("keyword")
    p.add_argument("--pages", type=int, default=1)
    p.add_argument("--details", type=int, default=0, help="抓多少条详情，0 表示不抓")
    p.add_argument("--tag", default=None)

    args = ap.parse_args()
    {"open": cmd_open, "search": cmd_search, "detail": cmd_detail,
     "harvest": cmd_harvest}[args.cmd](args)


if __name__ == "__main__":
    main()
