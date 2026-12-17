#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""eBay REST API 命令行工具（Browse / Stores / OAuth）

子命令：
  token                              应用级 token（client_credentials），不碰用户账号，用于查商品
  whoami                             用 refresh token 换 access token，打印剩余有效期
  search "<关键词>" [选项]            按关键词搜在售商品（Browse API），选品/看行情用
  item <itemId>                      单条商品详情
  cats                               读店铺分类（需用户 token）
  url / exchange <code>              手动走一次授权，换 refresh token

常用选项（search）：
  --limit N        条数，默认 50，最大 200
  --offset N       翻页偏移，上限 10000
  --seller 名称    只看某卖家的（例如 yourrcstore）
  --min / --max    价格区间（美元）
  --sort KEY       price / -price / newlyListed
  --condition CODE NEW / USED / ...
  --category ID    eBay 叶子类目 id
  --csv 路径       结果另存 CSV
  --json           打印原始 JSON 片段

示例：
  python3 ebay.py search "SCX24 tire" --limit 30 --sort -price
  python3 ebay.py search "1/10 crawler tire" --seller yourrcstore --csv mine.csv
  python3 ebay.py item 366033392967

凭证：~/.ebay-api/ebay.json（devid/appid/certid/runame/siteid）
token：~/.ebay-api/oauth.json（用户级，18 个月）、~/.ebay-api/app_token.json（应用级，约 2 小时，自动续）
"""
import base64
import csv
import hashlib
import json
import os
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

_CACHE_HOME = os.environ.get("EBAY_API_HOME") or os.path.expanduser("~/.ebay-api")
CFG = os.path.join(_CACHE_HOME, "ebay.json")
TOK_USED = [None]
TOK = os.path.join(_CACHE_HOME, "oauth.json")
APPTOK = os.path.join(_CACHE_HOME, "app_token.json")
TOKEN_URL = "https://api.ebay.com/identity/v1/oauth2/token"
API = "https://api.ebay.com"
USER_SCOPES = [
    "https://api.ebay.com/oauth/api_scope/sell.stores",
    "https://api.ebay.com/oauth/api_scope/sell.inventory",
    "https://api.ebay.com/oauth/api_scope/sell.account",
]


# ---------- 基础 ----------
def _parse_keyfile(path):
    """支持两种格式：JSON，或 data/ebay_key 那种分节的纯文本（优先 product 段）。"""
    if os.path.isdir(path):
        path = os.path.join(path, "ebay.json")
    if not os.path.exists(path):
        raise FileNotFoundError(path)
    txt = open(path, encoding="utf-8", errors="ignore").read()
    if txt.lstrip().startswith("{"):
        return json.loads(txt)
    sections, cur = {}, None
    for line in txt.splitlines():
        s = line.strip()
        if not s:
            continue
        low = s.lower()
        if low in ("sandbox", "sbx"):
            cur = "sandbox"
            sections.setdefault(cur, {})
            continue
        if low in ("product", "production", "prod", "prd"):
            cur = "product"
            sections.setdefault(cur, {})
            continue
        if cur and ":" in s:
            k, v = s.split(":", 1)
            k, v = k.strip().lower(), v.strip()
            if "appid" in k:
                sections[cur]["appid"] = v
            elif k.startswith("dev"):
                sections[cur]["devid"] = v
            elif "cert" in k:
                sections[cur]["certid"] = v
            elif "runame" in k:
                sections[cur]["runame"] = v
    return sections.get("product") or sections.get("sandbox") or {}


def _candidates():
    cands = []
    if os.environ.get("EBAY_KEY_FILE"):
        cands.append(os.environ["EBAY_KEY_FILE"])
    cands.append(CFG)
    # 仓库里的明文解出目录（secrets/ 优先；data/ 为旧位置兼容）
    p = os.getcwd()
    for _ in range(6):
        for base in (os.path.join(p, "secrets"), os.path.join(p, "data"),
                     os.path.join(p, "my_work_tree", "secrets"), os.path.join(p, "my_work_tree", "data")):
            cands.append(os.path.join(base, "ebay_key", "ebay.json"))  # 目录形态
            cands.append(os.path.join(base, "ebay_key"))               # 旧文本形态（兼容）
        p = os.path.dirname(p) or "/"
    for wt in (os.path.expanduser("~/Desktop/my_work_tree/secrets"),
               os.path.expanduser("~/Desktop/my_work_tree/data")):
        cands.append(os.path.join(wt, "ebay_key", "ebay.json"))
        cands.append(os.path.join(wt, "ebay_key"))
    return cands


def _auto_unpack():
    """加密包与本地明文指纹不一致（新机 / 钥匙已更新）时，跑 vault.sh unpack。"""
    p = os.getcwd()
    for _ in range(6):
        v = os.path.join(p, "vault.sh")
        if os.path.exists(v):
            enc = os.path.join(p, "secrets.enc.tar.gz")
            mark = os.path.join(p, "secrets", ".unpacked")
            try:
                h = hashlib.sha256(open(enc, "rb").read()).hexdigest()
            except Exception:
                return
            try:
                cur = open(mark).read().strip()
            except Exception:
                cur = ""
            if cur == h:
                return
            try:
                subprocess.run(["bash", v, "unpack"], cwd=p,
                               stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=40)
            except Exception:
                pass
            return
        p = os.path.dirname(p) or "/"


def cfg():
    _auto_unpack()
    merged, src = {}, None
    for f in _candidates():
        if not os.path.exists(f):
            continue
        try:
            d = _parse_keyfile(f)
        except Exception:
            continue
        if d.get("appid") and d.get("certid"):
            merged, src = dict(d), f
            break
    if not merged:
        sys.exit("找不到 eBay 凭证。放一份 ~/.ebay-api/ebay.json，\n"
                 "或把 appid/certid/runame 写进 <仓库>/secrets/ebay_key（其格式见 references/oauth.md）。")
    # runame 可能只存在于另一份文件里，补一下
    if not merged.get("runame"):
        for f in _candidates():
            if f == src or not os.path.exists(f):
                continue
            try:
                if _parse_keyfile(f).get("runame"):
                    merged["runame"] = _parse_keyfile(f)["runame"]
                    break
            except Exception:
                pass
    if not merged.get("runame"):
        sys.exit("凭证缺 runame（做用户级授权才需要，见 references/oauth.md）")
    merged["_source"] = src
    return merged


def basic(c):
    return "Basic " + base64.b64encode(f'{c["appid"]}:{c["certid"]}'.encode()).decode()


def post_token(c, form):
    req = urllib.request.Request(
        TOKEN_URL, data=urllib.parse.urlencode(form).encode(), method="POST")
    req.add_header("Authorization", basic(c))
    req.add_header("Content-Type", "application/x-www-form-urlencoded")
    try:
        with urllib.request.urlopen(req, timeout=40) as r:
            return r.status, json.loads(r.read().decode())
    except urllib.error.HTTPError as e:
        body = e.read().decode()[:600]
        try:
            body = json.loads(body)
        except Exception:
            pass
        return e.code, body


def app_token(force=False):
    """应用级 token：不需要用户登录，能查所有公开在售商品。"""
    c = cfg()
    if not force and os.path.exists(APPTOK):
        t = json.load(open(APPTOK))
        if t.get("expires_at", 0) - 60 > time.time():
            return t["access_token"]
    st, r = post_token(c, {"grant_type": "client_credentials",
                           "scope": "https://api.ebay.com/oauth/api_scope"})
    if st != 200 or "access_token" not in r:
        sys.exit(f"取应用 token 失败 HTTP {st}: {json.dumps(r, ensure_ascii=False)[:400]}")
    t = {"access_token": r["access_token"],
         "expires_at": time.time() + int(r.get("expires_in", 7200))}
    os.makedirs(os.path.dirname(APPTOK), exist_ok=True)
    json.dump(t, open(APPTOK, "w"), indent=2)
    os.chmod(APPTOK, 0o600)
    return t["access_token"]


def resolve_token_path():
    """用户 token 的位置：先本地缓存，再仓库里的加密备份。找不到返回 None。"""
    if os.path.exists(TOK):
        return TOK
    src = cfg().get("_source", "")
    cands = []
    if src:
        if os.path.isdir(src):
            cands.append(os.path.join(src, "oauth.json"))
        else:
            # EBAY_KEY_FILE 可能指向 data/ebay_key/ebay.json（目录形态里的文件），
            # 也可能指向旧的 ebay_key.txt。两种都要能找到同目录下的 oauth.json。
            d = os.path.dirname(src)
            cands.append(os.path.join(d, "oauth.json"))
            cands.append(os.path.join(d, "ebay_key", "oauth.json"))
            cands.append(os.path.join(d, "ebay_key_token.json"))
    for cand in cands:
        if os.path.exists(cand):
            return cand
    return None


def user_token(force=False):
    """用户级 token：店铺/库存等卖家侧接口才需要。"""
    c = cfg()
    tok_path = resolve_token_path()
    if not tok_path:
        sys.exit("没有用户 token，要先跑 url 拿 code 再 exchange（见 references/oauth.md）")
    TOK_USED[0] = tok_path
    t = json.load(open(tok_path))
    if not force and t.get("expires_at", 0) - 60 > time.time():
        return t["access_token"]
    st, r = post_token(c, {
        "grant_type": "refresh_token",
        "refresh_token": t["refresh_token"],
        "scope": " ".join(USER_SCOPES),
    })
    if st != 200 or "access_token" not in r:
        sys.exit(f"刷新用户 token 失败 HTTP {st}: {json.dumps(r, ensure_ascii=False)[:400]}")
    t["access_token"] = r["access_token"]
    t["expires_at"] = time.time() + int(r.get("expires_in", 7200))
    json.dump(t, open(tok_path, "w"), indent=2)
    os.chmod(tok_path, 0o600)
    return t["access_token"]


def call(path, token, marketplace="EBAY_US"):
    req = urllib.request.Request(API + path)
    req.add_header("Authorization", "Bearer " + token)
    req.add_header("Accept", "application/json")
    if marketplace:
        req.add_header("X-EBAY-C-MARKETPLACE-ID", marketplace)
    try:
        with urllib.request.urlopen(req, timeout=40) as r:
            return r.status, json.loads(r.read().decode() or "{}")
    except urllib.error.HTTPError as e:
        raw = e.read().decode()[:800]
        try:
            return e.code, json.loads(raw)
        except Exception:
            return e.code, raw


# ---------- 子命令 ----------
def cmd_search(args):
    opts, kw = parse_args(args)
    q = kw.get("q") or ""
    params = {"limit": str(min(int(opts.get("limit", 50)), 200))}
    if q:
        params["q"] = q
    if opts.get("offset"):
        params["offset"] = opts["offset"]
    if opts.get("sort"):
        # 支持 price / -price 写法，转成 eBay 语法
        s = opts["sort"]
        if s == "-price":
            s = "-price"
        params["sort"] = s
    if opts.get("category"):
        params["category_ids"] = opts["category"]

    if not q and not opts.get("category"):
        sys.exit("Browse 搜索必须带关键词或类目：eBay 不支持“只按卖家列全部商品”。\n"
                 "想扫某店铺的全部货，用几个品类词分别搜（如 tire / body / wheel / tool），"
                 "结果按 itemId 去重；或直接下 Seller Hub 的 all-active-listings 报表。")

    filters = []
    if opts.get("seller"):
        filters.append(f"sellers:{{{opts['seller']}}}")
    lo, hi = opts.get("min"), opts.get("max")
    if lo and hi:
        filters.append(f"price:[{lo}..{hi}]")
    elif lo:
        filters.append(f"price:[{lo}..]")
    elif hi:
        filters.append(f"price:[..{hi}]")
    if lo or hi:
        # 不带 priceCurrency 时 eBay 会直接忽略价格区间
        filters.append(f"priceCurrency:{opts.get('currency', 'USD')}")
    if opts.get("condition"):
        filters.append(f"conditions:{{{opts['condition']}}}")
    if not opts.get("include_out_of_stock"):
        filters.append("buyingOptions:{FIXED_PRICE|AUCTION}")
    if filters:
        params["filter"] = ",".join(filters)

    pages = int(opts.get("pages", 1))
    per = int(params["limit"])
    tok = app_token()
    items, total, seen = [], None, set()
    for p in range(pages):
        params["offset"] = str(int(opts.get("offset", 0)) + p * per)
        st, d = call("/buy/browse/v1/item_summary/search?" + urllib.parse.urlencode(params),
                     tok, opts.get("market", "EBAY_US"))
        if st != 200:
            sys.exit(f"搜索失败 HTTP {st}: {json.dumps(d, ensure_ascii=False)[:500]}")
        total = d.get("total", total)
        got = d.get("itemSummaries") or []
        for it in got:
            if it.get("itemId") not in seen:
                seen.add(it.get("itemId"))
                items.append(it)
        if len(got) < per:
            break
    print(f"# q={q or '*'} seller={opts.get('seller') or '-'} total={total} "
          f"返回={len(items)}")
    rows = []
    for it in items:
        price = it.get("price", {})
        ship = (it.get("shippingOptions") or [{}])[0]
        ship_cost = ship.get("shippingCost", {}).get("value")
        rows.append({
            "itemId": it.get("itemId"),
            "标题": (it.get("title") or "").replace("\n", " "),
            "价格": price.get("value"),
            "币种": price.get("currency"),
            "运费": ship_cost if ship_cost not in (None, "") else "见listing",
            "卖家": (it.get("seller") or {}).get("username"),
            "成色": it.get("condition"),
            "购买方式": ",".join(it.get("buyingOptions") or []),
            "类目": (it.get("leafCategoryIds") or [""])[0],
            "链接": f"https://www.ebay.com/itm/{legacy_id(it.get('itemId'))}",
        })
    show(rows)
    out = opts.get("csv")
    if out:
        with open(out, "w", newline="", encoding="utf-8-sig") as f:
            w = csv.DictWriter(f, fieldnames=list(rows[0].keys()) if rows else ["itemId"])
            w.writeheader()
            w.writerows(rows)
        print(f"\n已写 {out}（{len(rows)} 行）")
    if opts.get("json"):
        print(json.dumps(items[:2], ensure_ascii=False, indent=2)[:2000])


def cmd_item(args):
    opts, kw = parse_args(args)
    iid = kw.get("id") or (args[0] if args else "")
    if not iid:
        sys.exit("用法：ebay.py item <itemId>")
    st, d = call("/buy/browse/v1/item/" + urllib.parse.quote(full_id(iid), safe=""),
                 app_token(), opts.get("market", "EBAY_US"))
    if st != 200:
        sys.exit(f"取商品失败 HTTP {st}: {json.dumps(d, ensure_ascii=False)[:500]}")
    keep = ["itemId", "title", "price", "condition", "conditionDescription", "seller",
            "itemWebUrl", "categoryPath", "leafCategoryIds", "brand", "mpn",
            "estimatedAvailabilities", "shippingOptions", "returnTerms",
            "localizedAspects", "itemLocation", "image", "additionalImages"]
    slim = {k: d.get(k) for k in keep if k in d}
    print(json.dumps(slim, ensure_ascii=False, indent=2)[:6000])


def cmd_cats(args):
    st, d = call("/sell/stores/v1/store/categories", user_token())
    print("HTTP", st)
    print(json.dumps(d, ensure_ascii=False, indent=2)[:4000])


def cmd_where(args):
    c = cfg()
    print("凭证文件:", c["_source"])
    print("appid   :", c["appid"])
    print("devid   :", c.get("devid", "-"))
    print("certid  :", c["certid"][:12] + "…" + c["certid"][-4:])
    print("runame  :", c.get("runame"))
    print("token   :", resolve_token_path() or "（未找到，需用户级授权）")


def cmd_whoami(args):
    user_token()
    exp = json.load(open(TOK_USED[0])).get("expires_at", 0)
    print(f"用户 token 可用，剩余 {int(exp - time.time())} 秒；refresh token 独立有效期约 18 个月")


def cmd_url(args):
    c = cfg()
    print("https://auth.ebay.com/oauth2/authorize"
          f"?client_id={c['appid']}&response_type=code"
          f"&redirect_uri={urllib.parse.quote(c['runame'])}"
          f"&scope={urllib.parse.quote(' '.join(USER_SCOPES))}")
    print("\n浏览器打开 → 同意 → 复制回跳地址里的 code → ebay.py exchange <code>")


def cmd_exchange(args):
    c = cfg()
    code = args[0] if args else ""
    if not code:
        sys.exit("用法：ebay.py exchange <code>")
    st, r = post_token(c, {"grant_type": "authorization_code", "code": code,
                           "redirect_uri": c["runame"]})
    if "refresh_token" not in r:
        sys.exit(f"换取失败 HTTP {st}: {json.dumps(r, ensure_ascii=False)[:600]}")
    json.dump({"access_token": r["access_token"],
               "refresh_token": r["refresh_token"],
               "expires_at": time.time() + int(r.get("expires_in", 7200)),
               "refresh_expires_at": r.get("refresh_token_expires_in")},
              open(TOK, "w"), indent=2)
    os.chmod(TOK, 0o600)
    print("已拿 refresh token →", TOK)


# ---------- 工具 ----------
def parse_args(args):
    """极简解析：位置参数进 kw['q'|'id']，--k v 进 opts。"""
    opts, kw, i = {}, {}, 0
    words = []
    while i < len(args):
        a = args[i]
        if a.startswith("--"):
            k = a[2:]
            if i + 1 < len(args) and not args[i + 1].startswith("--"):
                opts[k] = args[i + 1]
                i += 2
            else:
                opts[k] = True
                i += 1
        else:
            words.append(a)
            i += 1
    if words:
        kw["q"] = " ".join(words)
        kw["id"] = words[0]
    return opts, kw


def legacy_id(iid):
    """Browse 返回的 itemId 形如 v1|366033392967|0，取中间段给人和网页用。"""
    if not iid:
        return ""
    return iid.split("|")[1] if "|" in iid else iid


def full_id(iid):
    """反过来的方向：Browse getItem 要求 v1|id|0 形式。"""
    return iid if "|" in iid else f"v1|{iid}|0"


def show(rows):
    if not rows:
        print("（无结果）")
        return
    for r in rows:
        print(f"{r['价格']:>8} {r['币种']:<4} 运{r['运费']} | {r['卖家']:<18} | {r['标题'][:78]}")
        print(f"{'':>8} {r['链接']}")


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print(__doc__)
        sys.exit(0)
    cmd, rest = sys.argv[1], sys.argv[2:]
    {"token": lambda a: print(app_token(force=True)[:24] + "..."),
     "whoami": cmd_whoami,
     "where": cmd_where,
     "search": cmd_search,
     "item": cmd_item,
     "cats": cmd_cats,
     "url": cmd_url,
     "exchange": cmd_exchange,
     }.get(cmd, lambda a: print(__doc__))(rest)
