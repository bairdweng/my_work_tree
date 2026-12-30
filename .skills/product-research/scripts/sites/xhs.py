#!/usr/bin/env python3
# [!] 浏览器口径：默认采集一律用豆包内置浏览器(bib)，禁止启动本地 Chrome/任何外部浏览器；本脚本走本地 Chrome 调试实例，仅当用户当次明确要求用本地 Chrome/调试实例/脚本时才可运行。
"""小红书适配器。搜索页卡片 + 笔记详情，只采集不分析。

用法（走统一入口 harvest.py）：
    PY=~/.reddit-harness/venv/bin/python
    S=.skills/product-research/scripts

    $PY $S/harvest.py --site xhs --subs "香奈儿 乐福鞋"                    # 只抓卡片（快）
    $PY $S/harvest.py --site xhs --subs "香奈儿 乐福鞋" --details          # 卡片 + 前 15 条详情
    $PY $S/harvest.py --site xhs --subs "香奈儿 乐福鞋,LV 达芙妮" --tag lv --details

字段落点：
    列表级 → id / title / score(点赞) / created(页面时间文案) / url(带 xsec_token) / extra.cover
    详情级 → extra.{desc, author, likes, collects, comments, shares, publish_at,
                    updated_at, ip_location, tags, images, video, note_type}
"""
import urllib.parse

SITE = "xhs"

PRESETS = {
    # 奢侈品鞋包方向常用词，README 里说明可自由用 --subs 覆盖
    "luxury": ["香奈儿 乐福鞋", "LV 达芙妮", "爱马仕 凯莉"],
    "chanel": ["香奈儿 乐福鞋", "chanel 26a", "chanel 书包扣"],
}

PAGE_DELAY = (4.0, 7.0)      # 关键词之间
SCROLL_WAIT = (2.2, 3.6)     # 滚动之间（小红书比 eBay 需要更慢）
MAX_PAGES = 12               # 单轮最多开几个搜索页
DETAIL_TOP_N = 5             # 小红书写内容看趋势，5 条样本足够，别一次开 15 个详情页
DETAIL_FROM_ALL = True       # 详情取本轮读到的全部卡片（不只是索引里的新条目）
                              # 原因：小红书笔记一旦进过全局索引就永远算"老帖"，
                              # 若只对新条目抓详情，重复跑同一关键词会一条详情都拿不到。
WAIT_SELECTOR = "section.note-item"
VERIFY_URL = "search_result"   # 落地 URL 不含这个说明被重定向到发现页，收的内容是无关 feed
DETAIL_SELECTOR = "#detail-title, .note-content"

EXTRACT_JS = r"""
() => [...document.querySelectorAll('section.note-item')].map(el => {
  const q = s => { const e = el.querySelector(s); return e ? (e.innerText || '').trim() : ''; };
  const a = el.querySelector('a.cover') || el.querySelector('a[href*="/search_result/"]') || el.querySelector('a[href*="/explore/"]');
  const img = el.querySelector('img');
  return {
    id: el.dataset.noteId || '',
    title: q('.footer .title') || q('.title'),
    score: q('.like-wrapper .count') || q('.count'),
    comments: '',
    created: q('.footer .time') || q('.time'),
    permalink: a ? a.getAttribute('href') : '',
    body: '',
    cover: img ? (img.currentSrc || img.src) : ''
  };
}).filter(x => /^[0-9a-f]{24}$/.test(x.id) && x.title && x.permalink)
"""

_DETAIL = r"""
() => {
  const s = window.__INITIAL_STATE__;
  const map = s && s.note && s.note.noteDetailMap;
  if (map) {
    const k = Object.keys(map)[0];
    const n = k && map[k] ? (map[k].note || null) : null;
    if (n) {
      const it = n.interactInfo || {};
      return {
        title: n.title || '', desc: n.desc || '',
        author: (n.user && n.user.nickname) || '',
        author_id: (n.user && n.user.userId) || '',
        note_type: n.type || '',
        publish_at: n.time || null, updated_at: n.lastUpdateTime || null,
        ip_location: n.ipLocation || '',
        likes: it.likedCount, collects: it.collectedCount,
        comments: it.commentCount, shares: it.shareCount,
        tags: (n.tagList || []).map(t => t.name),
        images: (n.imageList || []).length,
        video: n.video && n.video.media && n.video.media.stream && n.video.media.stream.h264
               && n.video.media.stream.h264[0] ? n.video.media.stream.h264[0].masterUrl : '',
        _from: 'state'
      };
    }
  }
  // 兜底：DOM（不可靠，只用来确认页面确实开了）
  const q = sel => { const e = document.querySelector(sel); return e ? (e.innerText || '').trim() : ''; };
  const t = q('#detail-title');
  if (!t) return null;
  return { title: t, desc: q('#detail-desc'), author: q('.author-container .username'),
           author_id: '', note_type: '', publish_at: null, updated_at: null,
           ip_location: '', likes: '', collects: '', comments: '', shares: '',
           tags: [...document.querySelectorAll('.note-text a.tag')].map(e => (e.innerText || '').trim()),
           images: 0, video: '', _from: 'dom' };
}
"""


def _count(v):
    """'1.2万' → 12000, '' → 0"""
    s = str(v or '').strip().replace('+', '').replace(',', '')
    if not s:
        return 0
    if s.endswith('万'):
        try:
            return int(float(s[:-1]) * 10000)
        except ValueError:
            return 0
    try:
        return int(float(s))
    except ValueError:
        return 0


def _iso(ms):
    try:
        import datetime as dt
        return dt.datetime.fromtimestamp(int(ms) / 1000).strftime('%Y-%m-%d %H:%M')
    except (TypeError, ValueError, OSError):
        return ''


def search_url(kw):
    """小红书搜索页关键词必须双重编码，单次编码会得到空页。"""
    return ("https://www.xiaohongshu.com/search_result?keyword="
            + urllib.parse.quote(urllib.parse.quote(kw, safe=''), safe='')
            + "&source=web_explore_feed")


def plan(objs, sorts):
    # 小红书没有"渠道"，sorts 只用于选择页内排序，当前统一走默认综合排序
    return [(o, "search", search_url(o)) for o in objs]


def normalize(raw, obj, sort):
    href = raw.get('permalink') or ''
    if href and not href.startswith('http'):
        href = "https://www.xiaohongshu.com" + (href if href.startswith('/') else '/' + href)
    return {
        "id": f"{SITE}:{raw['id']}",
        "site": SITE,
        "source": obj,
        "channel": sort,
        "title": raw.get('title', ''),
        "url": href,                       # 带 xsec_token，进详情必须用它
        "score": _count(raw.get('score')),  # 点赞
        "engagements": 0,                   # 列表页没有评论数，详情补
        "created": raw.get('created', ''),  # 页面时间文案："1天前" / "编辑于 09-28"
        "text": '',
        "extra": {"cover": raw.get('cover', '')},
    }


def fetch_details(page, rec):
    """打开笔记详情，读内嵌状态。写回 rec（含 extra）。"""
    url = rec.get("url")
    if not url:
        rec["extra"]["detail_ok"] = False
        return rec
    try:
        page.goto(url, wait_until="domcontentloaded", timeout=45000)
        page.wait_for_timeout(3800)
        d = page.evaluate(_DETAIL)
    except Exception:
        d = None
    if not d:
        rec["extra"]["detail_ok"] = False
        return rec

    rec["extra"].update({
        "detail_ok": True,
        "detail_from": d.get("_from"),
        "author": d.get("author", ""),
        "author_id": d.get("author_id", ""),
        "note_type": d.get("note_type", ""),
        "desc": d.get("desc", ""),
        "likes": _count(d.get("likes")),
        "collects": _count(d.get("collects")),
        "comments": _count(d.get("comments")),
        "shares": _count(d.get("shares")),
        "publish_at": _iso(d.get("publish_at")),
        "updated_at": _iso(d.get("updated_at")),
        "ip_location": d.get("ip_location", ""),
        "tags": d.get("tags", []),
        "images": d.get("images", 0),
        "video": d.get("video", ""),
    })
    rec["engagements"] = rec["extra"]["comments"]      # 评论数参与排序
    if d.get("title"):
        rec["title"] = d["title"]
    return rec
