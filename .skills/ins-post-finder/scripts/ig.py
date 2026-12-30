#!/usr/bin/env python3
# [!] 浏览器口径：默认采集一律用豆包内置浏览器(bib)，禁止启动本地 Chrome/任何外部浏览器；本脚本走本地 Chrome 调试实例，仅当用户当次明确要求用本地 Chrome/调试实例/脚本时才可运行。
"""Instagram 帖子检索（只出列表，不下载图片）。

设计要点：
- 复用带登录态的 Chrome（CDP 9222），登录态在 ~/.chrome-debug-profile 里
- 启动 Chrome 时用 `open -gj` + 窗口放到屏幕外，不抢焦点、不弹窗
- 没有任何窗口时也不会打扰：页面在后台标签里跑，跑完就关

用法：
    python ig.py search --tag chanelloafers --limit 20
    python ig.py search --q "chanel quilted loafers" --limit 15
    python ig.py search --tag chanelloafers --detail 6      # 额外取账号/文案
    python ig.py login                                      # 需要登录时开一次可见窗口
"""
import argparse, json, os, re, subprocess, sys, time, datetime, urllib.request

PORT = os.environ.get("IG_PORT", "9222")
PROFILE = os.path.expanduser(os.environ.get("IG_PROFILE", "~/.chrome-debug-profile"))
BASE = f"http://127.0.0.1:{PORT}"
ALPHABET = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789-_"
IG_EPOCH = 1314220021721


def log(*a):
    print(*a, file=sys.stderr, flush=True)


def port_alive():
    try:
        urllib.request.urlopen(f"{BASE}/json/version", timeout=2).read()
        return True
    except Exception:
        return False


def launch_hidden():
    """用 open -gj 起 Chrome：不激活、窗口放到屏幕外，用户看不到。"""
    subprocess.run([
        "open", "-gj", "-na", "Google Chrome", "--args",
        f"--remote-debugging-port={PORT}",
        f"--user-data-dir={PROFILE}",
        "--no-first-run", "--no-default-browser-check",
        "--window-position=-3000,-3000", "--window-size=1200,900",
        "about:blank",
    ], check=False)
    for _ in range(30):
        time.sleep(0.5)
        if port_alive():
            return True
    return False


def launch_visible():
    """一次性登录用：正常可见窗口。"""
    subprocess.run([
        "open", "-na", "Google Chrome", "--args",
        f"--remote-debugging-port={PORT}",
        f"--user-data-dir={PROFILE}",
        "--no-first-run", "--no-default-browser-check",
        "https://www.instagram.com/accounts/login/",
    ], check=False)
    for _ in range(40):
        time.sleep(0.5)
        if port_alive():
            return True
    return False


def ensure_browser(visible=False):
    if port_alive():
        return True
    return launch_visible() if visible else launch_hidden()


def shortcode_date(code):
    n = 0
    for ch in code:
        n = n * 64 + ALPHABET.index(ch)
    ms = (n >> 23) + IG_EPOCH
    return datetime.datetime.fromtimestamp(ms / 1000, datetime.timezone(datetime.timedelta(hours=8)))


def parse_alt_date(alt):
    m = re.search(r"on ([A-Z][a-z]+ \d{1,2}),? ?(\d{4})", alt or "")
    if not m:
        return None
    try:
        return datetime.datetime.strptime(f"{m.group(1)} {m.group(2)}", "%B %d %Y").replace(
            tzinfo=datetime.timezone(datetime.timedelta(hours=8)))
    except ValueError:
        return None


GRID_JS = """() => {
  const out = [];
  document.querySelectorAll('main a[href*="/p/"],main a[href*="/reel/"]').forEach(a => {
    const m = a.getAttribute('href').match(/\\/(p|reel)\\/([A-Za-z0-9_-]+)/);
    if (!m) return;
    const img = a.querySelector('img');
    out.push({code: m[2], type: m[1], src: img ? img.src : '', alt: img ? (img.alt || '') : ''});
  });
  return out;
}"""


def scrape(page, url, scrolls=6):
    page.goto(url, wait_until="domcontentloaded", timeout=60000)
    page.wait_for_timeout(4500)
    for _ in range(scrolls):
        page.mouse.wheel(0, 3000)
        page.wait_for_timeout(1600)
    return page.evaluate(GRID_JS)


DETAIL_JS = """() => {
  const g = s => { const e = document.querySelector(s); return e ? (e.getAttribute('content') || e.getAttribute('datetime') || '') : '' };
  const al = [...document.querySelectorAll('article header a[href^="/"]')].map(a => a.getAttribute('href'));
  return {img: g('meta[property="og:image"]'), title: g('meta[property="og:title"]'),
          time: g('time'), author: al[0] || ''};
}"""


def main():
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("search")
    s.add_argument("--tag")
    s.add_argument("--q")
    s.add_argument("--limit", type=int, default=20)
    s.add_argument("--scrolls", type=int, default=6)
    s.add_argument("--detail", type=int, default=0, help="给前 N 条补账号/文案（更慢）")
    s.add_argument("--json", action="store_true")
    sub.add_parser("login")
    args = ap.parse_args()

    from playwright.sync_api import sync_playwright

    if args.cmd == "login":
        ensure_browser(visible=True)
        print("已打开可见窗口，登录完成后不用关，直接跑 search 即可。")
        return

    if not (args.tag or args.q):
        sys.exit("要给 --tag 或 --q")

    if not ensure_browser():
        sys.exit("Chrome 起不来，检查是否装了 Google Chrome")

    with sync_playwright() as p:
        b = p.chromium.connect_over_cdp(BASE)
        ctx = b.contexts[0]
        page = ctx.new_page()
        try:
            page.goto("https://www.instagram.com/", wait_until="domcontentloaded", timeout=60000)
            page.wait_for_timeout(2500)
            logged = page.evaluate("() => !!document.querySelector('a[href=\"/direct/inbox/\"]')")
        except Exception as e:
            page.close()
            sys.exit(f"打开 Instagram 失败：{e}")

        if not logged:
            page.close()
            sys.exit("未登录：先跑一次  python ig.py login  登录，之后就能静默检索")

        urls = []
        if args.tag:
            urls.append(f"https://www.instagram.com/explore/tags/{args.tag.strip('#/')}/")
        if args.q:
            from urllib.parse import quote
            urls.append(f"https://www.instagram.com/explore/search/keyword/?q={quote(args.q)}")

        raw = []
        for u in urls:
            try:
                raw += scrape(page, u, args.scrolls)
            except Exception as e:
                log(f"[跳过] {u}: {e}")
            time.sleep(1.5)

        seen, rows = set(), []
        for it in raw:
            if it["code"] in seen:
                continue
            seen.add(it["code"])
            d = parse_alt_date(it["alt"]) or shortcode_date(it["code"])
            rows.append({"code": it["code"], "type": it["type"],
                         "date": d.strftime("%Y-%m-%d"),
                         "url": f"https://www.instagram.com/{it['type']}/{it['code']}/"})
        rows.sort(key=lambda r: r["date"], reverse=True)
        rows = rows[: args.limit]

        if args.detail:
            for r in rows[: args.detail]:
                try:
                    page.goto(r["url"], wait_until="domcontentloaded", timeout=45000)
                    page.wait_for_timeout(2200)
                    d = page.evaluate(DETAIL_JS)
                    r["author"] = (d.get("author") or "").strip("/")
                    m = re.search(r'Instagram 用户 (.+?) : ?"', d.get("title", ""))
                    r["account_cn"] = m.group(1) if m else ""
                    body = d.get("title", "")
                    r["caption"] = body.split('"', 1)[-1].rsplit('"', 1)[0][:120] if '"' in body else ""
                    if d.get("time"):
                        r["date"] = d["time"][:10]
                except Exception as e:
                    log(f"[详情失败] {r['code']}: {e}")
                time.sleep(1.2)

        page.close()

    if args.json:
        print(json.dumps(rows, ensure_ascii=False, indent=1))
    else:
        print(f"\n共 {len(rows)} 条（按日期倒序）\n")
        for r in rows:
            extra = ""
            if r.get("author") or r.get("account_cn"):
                extra = f"  @{r.get('author') or r.get('account_cn')}"
            print(f"- {r['date']}{extra}  {r['url']}")
            if r.get("caption"):
                print(f"    {r['caption']}")


if __name__ == "__main__":
    main()
