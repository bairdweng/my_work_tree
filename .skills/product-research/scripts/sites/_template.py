#!/usr/bin/env python3
# [!] 浏览器口径：默认采集一律用豆包内置浏览器(bib)，禁止启动本地 Chrome/任何外部浏览器；本脚本走本地 Chrome 调试实例，仅当用户当次明确要求用本地 Chrome/调试实例/脚本时才可运行。
"""站点适配器模板。加新站点（eBay / Amazon）就复制本文件改名，再实现下面 5 个东西。

harvest.py 会自动发现 sites/ 下所有名字不以 _ 开头的模块。

必须实现：
    SITE              站点标识，会作为 id 前缀，如 "ebay"
    PRESETS           {预设名: [对象列表]}，对象可以是板块 / 类目 / 搜索词
    PAGE_DELAY        两次开页的间隔 (min, max) 秒
    SCROLL_WAIT       每次滚动的间隔 (min, max) 秒
    MAX_PAGES         单轮最多开几页
    WAIT_SELECTOR     页面里代表"内容已加载"的选择器，等不到就判定为空
    EXTRACT_JS        在页面里执行的 JS，返回数组，每项至少含 id / title / score / url
    plan(objs, sorts) 返回 [(对象, 渠道, url)]，即这一轮要打开哪些页面
    normalize(raw, obj, sort)  把页面元素整理成统一记录格式

可选：
    fetch_details(page, rec)   补充详情（评论、销量等），harvest.py --details 时调用
"""

SITE = "example"
PRESETS = {"demo": ["home"]}
PAGE_DELAY = (5.0, 8.0)
SCROLL_WAIT = (1.5, 2.5)
MAX_PAGES = 20
WAIT_SELECTOR = "div"

EXTRACT_JS = """
() => [...document.querySelectorAll('div.item')].map(e => ({
  id: e.getAttribute('data-id') || '',
  title: e.innerText.slice(0, 200),
  score: 0,
  comments: 0,
  created: '',
  permalink: e.querySelector('a')?.href || '',
  body: ''
}))
"""


def plan(objs, sorts):
    return [(o, s, f"https://example.com/{o}") for o in objs for s in sorts]


def normalize(raw, obj, sort):
    return {
        "id": f"{SITE}:{raw['id']}",
        "site": SITE,
        "source": obj,
        "channel": sort,
        "title": raw.get("title", ""),
        "url": raw.get("permalink", ""),
        "score": raw.get("score", 0),
        "engagements": raw.get("comments", 0),
        "created": raw.get("created", ""),
        "text": raw.get("body", ""),
        "extra": {},
    }