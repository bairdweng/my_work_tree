#!/usr/bin/env python3
# [!] 浏览器口径：默认采集一律用豆包内置浏览器(bib)，禁止启动本地 Chrome/任何外部浏览器；本脚本走本地 Chrome 调试实例，仅当用户当次明确要求用本地 Chrome/调试实例/脚本时才可运行。
"""eBay 适配器：抓搜索结果，输出「需求 vs 供给」原始数据。

用法（配合 harvest.py）：
    # 全新在架
    harvest.py --site ebay --subs "ebay.com|rc car parts,ebay.co.uk|rc car parts" \
        --sorts active --scrolls 6 --tag ebay-rc
    # 近 30 天全新已售（需求侧）
    harvest.py --site ebay --subs "ebay.com|rc car parts" --sorts sold --scrolls 6 --tag ebay-rc

对象格式：<域名>|<关键词>，域名不带 https://，如 ebay.com / ebay.co.uk / ebay.de。

数据口径：
- active 渠道 → 在架（供给）：页数 × 每页条数 ≈ 卖家铺货密度
- sold   渠道 → 已售（需求）：LH_Sold=1&LH_Complete=1，带成交日期
- 一律 LH_ItemCondition=1000（全新）
- 每页 240 条（_ipg=240），比翻多页更省开页次数，风控更安全
"""
import re
from urllib.parse import quote_plus

SITE = "ebay"
PRESETS = {
    # 美区单站（默认，最省风控）
    "rc": ["ebay.com|rc car parts"],
    # 三站对比（英/德站已售页需要单独授权，通常只取在架）
    "rc3": ["ebay.com|rc car parts", "ebay.co.uk|rc car parts", "ebay.de|rc car parts"],
}
PAGE_DELAY = (6.0, 9.0)
SCROLL_WAIT = (1.2, 2.2)
MAX_PAGES = 12
WAIT_SELECTOR = "ul.srp-results li, li.s-card"

# 只取卡片文本，价格/销量/卖家/日期都在文本里，用正则在本地解析。
# 这样 eBay 改 class 名也不至于全废，最多是解析规则要调。
EXTRACT_JS = """
() => {
  // 美国站用 li.s-card，英/德站用 ul.srp-results > li[data-viewport]，两条都兜住
  let nodes = [...document.querySelectorAll('ul.srp-results li[data-viewport], ul.srp-results li.s-card')];
  if (!nodes.length) nodes = [...document.querySelectorAll('li.s-card, li.s-item')];
  return nodes.map(e => {
    const a = [...e.querySelectorAll('a')].find(x => /\\/itm\\/\\d{9,}/.test(x.href || ''));
    if (!a) return null;
    const m = a.href.match(/\\/itm\\/(\\d{9,15})/);
    return {
      id: m ? m[1] : '',
      text: (e.innerText || '').replace(/\\s+/g, ' ').trim().slice(0, 600),
      url: a.href.split('?')[0],
      img: (e.querySelector('img') || {}).src || ''
    };
  }).filter(x => x && x.id);
}
"""

CUR = {"$": "USD", "£": "GBP", "€": "EUR", "元": "CNY"}

# eBay 按访问 IP 本地化：大陆 IP 下界面中文、金额以「元」计价。
# 三个站点都落成 CNY，反而方便跨站比价；报告里按固定汇率折美元。
PRICE_RE = re.compile(r"(?:([$£€])\s?([\d,]+\.\d{2})|([\d,]+\.\d{2})\s?元)")
SOLD_RE = re.compile(r"(?:已售出\s*([\d,]+)\s*件|([\d,]+)\s*\+?\s*sold)", re.I)
DATE_RE = re.compile(
    r"(?:Sold|Verkauft|Vendu)\s+(\w{3,9})\.?\s+(\d{1,2}),?\s+(\d{4})", re.I)
DATE_CN_RE = re.compile(r"已售出\s*(\d{4})\s*年\s*(\d{1,2})\s*月\s*(\d{1,2})\s*日")
WATCH_RE = re.compile(r"([\d,]+)\s+watchers?", re.I)
MINUS_RE = re.compile(r"([\d,]+)\s+available", re.I)

# ---- 详情页解析（fetch_details 用）
# 「已售出 35 件」是单条 listing 的累计成交，这才是真实需求；
# 搜索结果页只看得到卡片，看不到这个数。
D_ITEM_SOLD_RE = re.compile(r"已售出\s*([\d,]+)\s*件(?!\s*物品)|([\d,]+)\s+sold(?!\s*items?)", re.I)
D_SELLER_TOTAL_RE = re.compile(r"已售出\s*([\d.,]+\s*万?)\s*件物品|([\d.,]+K?)\s+items sold", re.I)
D_STOCK_RE = re.compile(r"库存超过\s*([\d,]+)\s*件|库存\s*([\d,]+)\s*件|More than\s*([\d,]+)\s+available|([\d,]+)\s+available", re.I)
D_LAST_RE = re.compile(r"最后一件|Last one", re.I)
D_WATCH_RE = re.compile(r"([\d,]+)\s*位追踪者|([\d,]+)\s*(?:people watching|watchers?)", re.I)


def plan(objs, sorts):
    """objs 里每项是 'domain|keyword'。返回 (干净标签, 渠道, url)。"""
    out = []
    for o in objs:
        if "|" not in o:
            raise SystemExit(f"[错误] eBay 对象格式应为 'ebay.com|关键词'，收到：{o}")
        domain, kw = [x.strip() for x in o.split("|", 1)]
        label = f"{domain.replace('.', '-')}-" + re.sub(r"[^a-z0-9]+", "-", kw.lower()).strip("-")
        for s in sorts:
            q = [
                f"https://{domain}/sch/i.html",
                f"_nkw={quote_plus(kw)}",
                "_ipg=240",
                "LH_ItemCondition=1000",          # 只要全新
            ]
            if s == "sold":
                q += ["LH_Sold=1", "LH_Complete=1", "_sop=13"]   # 已售，按时间倒序
            elif s == "active":
                q += ["_sop=12"]                                   # 在架，按最新上架
            out.append((label, s, "?".join([q[0], "&".join(q[1:])])))
    return out


def _num(s):
    return float(s.replace(",", "")) if s else 0.0


def normalize(raw, obj, sort):
    text = raw.get("text") or ""
    pm = PRICE_RE.search(text)
    if pm and pm.group(1):
        price, currency = _num(pm.group(2)), CUR.get(pm.group(1), "")
    elif pm:
        price, currency = _num(pm.group(3)), "CNY"
    else:
        price, currency = 0.0, ""

    sold = 0
    sm = SOLD_RE.search(text)
    if sm:
        sold = int(re.sub(r"\D", "", sm.group(1) or sm.group(2) or "0") or 0)

    wm = re.search(r"(?:([\d,]+)\s*位追踪者|([\d,]+)\s*(?:people watching|watchers?)|([\d,]+)\s*人正在关注)", text, re.I)
    watchers = int(re.sub(r"\D", "", wm.group(1) or wm.group(2) or wm.group(3) or "0") or 0) if wm else 0

    dm = DATE_RE.search(text)
    sold_date = f"{dm.group(1)} {dm.group(2)} {dm.group(3)}" if dm else ""
    cn = DATE_CN_RE.search(text)
    if cn:
        sold_date = f"{cn.group(1)}-{int(cn.group(2)):02d}-{int(cn.group(3)):02d}"

    # 标题：卡片文本开头到"Opens in a new window"/成色/价格之前的部分
    title = re.split(
        r"\s*(?:在新窗口或标签中打开|Opens in a new window.*|New Listing|全新|二手|"
        r"Brand New|Pre-Owned|Open Box|或议价|or Best Offer|Best Offer|"
        r"[$\u00a3\u20ac]\s?\d|[\d,]+\.\d{2}\s?元)", text, maxsplit=1)[0]
    title = DATE_CN_RE.sub("", title)
    title = re.sub(r"^\s*(?:已售出|Sold)\s*", "", title)
    title = re.sub(r"\s+", " ", title).strip()[:160] or text[:80]

    sponsored = bool(re.search(r"\bSponsored\b|\bGesponsert\b|助赞", text, re.I))
    seller, seller_fb, seller_pct = "", "", ""
    m2 = re.search(r"([\w.\-]{2,30})\s+([\d.]+)%\s*(?:好评率|positive)", text, re.I)
    if m2:
        seller, seller_pct = m2.group(1), m2.group(2)
        m3 = re.search(r"\(([\d.,]+K?)\)", text[m2.end():m2.end() + 20])
        seller_fb = m3.group(1) if m3 else ""

    ship_m = re.search(r"\+\s*([\d,]+\.\d{2})\s*元\s*运费", text)
    ship = _num(ship_m.group(1)) if ship_m else 0.0
    free_ship = bool(re.search(r"免运费|免费运送|Free shipping|Free postage", text, re.I))

    loc_m = re.search(r"发货地：\s*([\u4e00-\u9fa5]{2,10}|[A-Za-z][A-Za-z .]{1,20}?)(?=\s|$)", text)
    location = loc_m.group(1).strip() if loc_m else ""

    free_ret = bool(re.search(r"免费退货|Free returns|Free return", text, re.I))
    best_offer = bool(re.search(r"或议价|Best Offer", text, re.I))

    # 划线原价：价格后面紧跟的第二个金额
    list_price = 0.0
    lm = re.search(r"[\d,]+\.\d{2}元([\d,]+\.\d{2})元", text)
    if lm:
        list_price = _num(lm.group(1))

    return {
        "id": f"{SITE}:{raw['id']}",
        "site": SITE,
        "source": obj,
        "channel": sort,
        "title": title,
        "url": raw.get("url", ""),
        "score": sold,                       # 统一用销量当 score，便于排序
        "engagements": watchers,
        "created": sold_date,
        "text": text[:300],
        "extra": {
            "price": price,
            "currency": currency,
            "sold": sold,
            "watchers": watchers,
            "seller": seller,
            "seller_pct": seller_pct,
            "seller_fb": seller_fb,
            "shipping": ship,
            "free_shipping": free_ship,
            "location": location,
            "free_returns": free_ret,
            "best_offer": best_offer,
            "list_price": list_price,
            "sponsored": sponsored,
            "sold_date": sold_date,
            "thumb": raw.get("img", ""),
        },
    }


def _g(m, *idx):
    for i in idx:
        if m and m.group(i):
            return m.group(i)
    return ""


def fetch_details(page, rec):
    """打开 item 页，补三个判品硬指标：单条已售件数、库存、卖家总销量。

    搜索结果页的 sold 字段只对 sold 渠道有值（且是"成交条目"），
    在架商品看它等于 0。真正判断需求的是这里的 detail_sold。
    """
    ex = rec["extra"]
    ex.setdefault("detail_sold", None)
    ex.setdefault("stock", None)
    ex.setdefault("seller_total", "")
    ex.setdefault("detail_ok", False)
    try:
        page.goto(rec["url"], wait_until="domcontentloaded", timeout=45000)
        page.wait_for_timeout(2200)
        txt = page.evaluate("() => document.body ? document.body.innerText : ''")
    except Exception:
        return rec

    if not txt:
        return rec

    m = D_ITEM_SOLD_RE.search(txt)
    if m:
        ex["detail_sold"] = int(re.sub(r"\D", "", _g(m, 1, 2) or "0") or 0)

    m = D_SELLER_TOTAL_RE.search(txt)
    if m:
        ex["seller_total"] = _g(m, 1, 2).replace(" ", "")

    m = D_STOCK_RE.search(txt)
    if m:
        ex["stock"] = int(re.sub(r"\D", "", _g(m, 1, 2, 3, 4) or "0") or 0)
    elif D_LAST_RE.search(txt):
        ex["stock"] = 1

    m = D_WATCH_RE.search(txt)
    if m:
        ex["watchers"] = int(re.sub(r"\D", "", _g(m, 1, 2) or "0") or 0)

    ex["detail_ok"] = True
    return rec