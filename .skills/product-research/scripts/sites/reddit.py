#!/usr/bin/env python3
# [!] 浏览器口径：默认采集一律用豆包内置浏览器(bib)，禁止启动本地 Chrome/任何外部浏览器；本脚本走本地 Chrome 调试实例，仅当用户当次明确要求用本地 Chrome/调试实例/脚本时才可运行。
"""Reddit 适配器。只写 Reddit 特有的东西：板块清单、开哪些页、怎么从页面读帖子。

通用逻辑（连接、滚动、限流、索引、落库）在 common.py，不要在这里重复。
"""
import time

SITE = "reddit"
BASE = "https://www.reddit.com"
WAIT_SELECTOR = "shreddit-post"

# 预设：板块清单 + 默认排序
PRESETS = {
    "rc": ["rccars", "rcdrift", "radiocontrol", "traxxas", "arrma", "rccrawler"],
    "micro": ["SCX24", "fcx18", "scx30"],          # 微缩爬车（用户主营方向）
    "drift": ["rcdrift", "rccars"],
    "maker": ["robotics", "diydrones", "3Dprinting", "functionalprint", "diyelectronics", "arduino"],
}

# 站内节奏：Reddit 容忍度尚可，但别快
PAGE_DELAY = (4.0, 7.0)
SCROLL_WAIT = (1.2, 2.0)
MAX_PAGES = 40

EXTRACT_JS = """
() => [...document.querySelectorAll('shreddit-post')].map(e => ({
  id: (e.getAttribute('id') || '').replace('t3_', ''),
  title: e.getAttribute('post-title') || '',
  score: parseInt(e.getAttribute('score') || '0', 10),
  comments: parseInt(e.getAttribute('comment-count') || '0', 10),
  created: e.getAttribute('created-timestamp') || '',
  permalink: 'https://www.reddit.com' + (e.getAttribute('permalink') || ''),
  author: e.getAttribute('author') || '',
  sub: e.getAttribute('subreddit-name') || '',
  post_type: e.getAttribute('post-type') || '',
  domain: e.getAttribute('domain') || '',
  flair: (e.querySelector('[slot="flair"]')?.innerText || '').trim(),
  body: (e.querySelector('[slot="text-body"]')?.innerText || '').slice(0, 2000)
}))
"""

COMMENTS_JS = """
(n) => [...document.querySelectorAll('shreddit-comment')]
  .filter(c => c.getAttribute('depth') === '0')
  .slice(0, n)
  .map(c => ({
    score: parseInt(c.getAttribute('score') || '0', 10),
    body: ((c.querySelector('[slot="comment"]')?.innerText) || '').trim().slice(0, 400)
  }))
  .filter(c => c.body && c.body !== '[deleted]' && c.body !== '[removed]')
"""


def plan(subs, sorts):
    """返回要打开的页面列表：[(板块, 排序, url)]"""
    out = []
    for sub in subs:
        for sort in sorts:
            url = f"{BASE}/r/{sub}/{sort}/"
            if sort == "top":
                url += "?t=year"
            out.append((sub, sort, url))
    return out


def normalize(raw, sub, sort):
    """把页面元素整理成统一记录格式（跨站点同一套字段）。"""
    return {
        "id": f"{SITE}:{raw['id']}",
        "site": SITE,
        "source": raw.get("sub") or sub,
        "channel": sort,
        "title": (raw.get("title") or "").strip(),
        "url": raw.get("permalink") or "",
        "score": raw.get("score", 0),
        "engagements": raw.get("comments", 0),
        "created": raw.get("created") or "",
        "text": (raw.get("body") or "").strip()[:2000],
        "extra": {
            "author": raw.get("author"),
            "flair": raw.get("flair"),
            "post_type": raw.get("post_type"),
            "domain": raw.get("domain"),
        },
    }


def fetch_details(page, rec):
    """可选：补充细节（评论）。只对高分帖调用。"""
    try:
        page.goto(rec["url"] + "?sort=top", wait_until="domcontentloaded", timeout=45000)
        page.wait_for_timeout(2500)
        page.mouse.wheel(0, 1200)
        page.wait_for_timeout(1200)
        rec["extra"]["comments"] = page.evaluate(COMMENTS_JS, 8)
    except Exception:
        rec["extra"]["comments"] = []


def list_subscribed(page):
    """读用户订阅的板块。新版页面是空壳，必须走 old.reddit。"""
    page.goto("https://old.reddit.com/subreddits/mine/", wait_until="domcontentloaded", timeout=45000)
    page.wait_for_timeout(2000)
    subs = page.evaluate("""
      () => [...document.querySelectorAll('.subreddit a.title')]
        .map(a => (a.textContent || '').split(':')[0].trim().replace('r/', ''))
        .filter(Boolean)
    """)
    return [s for s in dict.fromkeys(subs)]