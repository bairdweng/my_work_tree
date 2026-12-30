#!/usr/bin/env python3
# [!] 浏览器口径：默认采集一律用豆包内置浏览器(bib)，禁止启动本地 Chrome/任何外部浏览器；本脚本走本地 Chrome 调试实例，仅当用户当次明确要求用本地 Chrome/调试实例/脚本时才可运行。
"""通用能力：CDP 连接、滚动抓取、限流、全局索引、任务目录。

站点无关。任何站点适配器（sites/*.py）都复用这里，不要重复实现。
"""
import json
import pathlib
import random
import time
from datetime import datetime, timezone

SKILL_DIR = pathlib.Path(__file__).resolve().parent.parent
REPO = SKILL_DIR.parent.parent
DATA = REPO / "data" / "product-research"
RUNS = DATA / "runs"
INDEX_FILE = DATA / "index" / "posts.jsonl"
ARCHIVE = DATA / "_archive"
SUBS_FILE = DATA / "subs.json"

CDP = "http://127.0.0.1:9222"


def log(msg=""):
    print(msg, flush=True)


def now_iso():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def ensure_dirs():
    for d in (RUNS, INDEX_FILE.parent, ARCHIVE):
        d.mkdir(parents=True, exist_ok=True)


# ---------------------------------------------------------------- 索引

class Index:
    """全局去重索引。key = "<site>:<id>"，跨站点通用。"""

    def __init__(self):
        self.rows = {}
        if INDEX_FILE.exists():
            for line in INDEX_FILE.read_text(encoding="utf-8").splitlines():
                line = line.strip()
                if not line:
                    continue
                try:
                    r = json.loads(line)
                    self.rows[r["id"]] = r
                except (json.JSONDecodeError, KeyError):
                    continue

    def __len__(self):
        return len(self.rows)

    def add(self, rec, run_id):
        """新帖返回 True；已存在则更新计数与分数历史，返回 False。"""
        rid = rec["id"]
        old = self.rows.get(rid)
        if old is None:
            rec["first_run"] = run_id
            rec["last_run"] = run_id
            rec["hits"] = 1
            rec["score_history"] = [{"date": run_id.split("_")[0], "score": rec.get("score", 0)}]
            self.rows[rid] = rec
            return True

        old["last_run"] = run_id
        old["hits"] = old.get("hits", 1) + 1
        if rec.get("score") is not None and rec["score"] != old.get("score"):
            old.setdefault("score_history", []).append(
                {"date": run_id.split("_")[0], "score": rec["score"]}
            )
            old["score"] = rec["score"]          # 保留最新分数
            old["score_max"] = max(old.get("score_max", 0), rec["score"])
        if rec.get("engagements") and rec["engagements"] != old.get("engagements"):
            old["engagements"] = rec["engagements"]
        return False

    def save(self):
        INDEX_FILE.parent.mkdir(parents=True, exist_ok=True)
        tmp = INDEX_FILE.with_suffix(".tmp")
        with tmp.open("w", encoding="utf-8") as f:
            for r in self.rows.values():
                f.write(json.dumps(r, ensure_ascii=False) + "\n")
        tmp.replace(INDEX_FILE)


def make_run_dir(run_id):
    d = RUNS / run_id
    (d / "raw").mkdir(parents=True, exist_ok=True)
    return d


# ---------------------------------------------------------------- 限流

class RateLimiter:
    def __init__(self, page_delay=(4.0, 7.0), scroll_wait=(1.2, 2.0), max_pages=40):
        self.page_delay = page_delay
        self.scroll_wait = scroll_wait
        self.max_pages = max_pages
        self.pages = 0

    def before_page(self):
        if self.pages >= self.max_pages:
            raise SystemExit(f"[中止] 达到单轮页面上限 {self.max_pages}")
        self.pages += 1

    def after_page(self):
        time.sleep(random.uniform(*self.page_delay))

    def scroll_pause(self):
        time.sleep(random.uniform(*self.scroll_wait))


# ---------------------------------------------------------------- 浏览器

def connect():
    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        raise SystemExit("[错误] 没装 playwright，先跑 setup.sh")

    p = sync_playwright().start()
    try:
        browser = p.chromium.connect_over_cdp(CDP)
    except Exception as e:
        raise SystemExit(f"[错误] 连不上 {CDP}：{e}\n       先跑 start.sh 把浏览器起起来")

    ctx = browser.contexts[0] if browser.contexts else browser.new_context()
    page = ctx.pages[0] if ctx.pages else ctx.new_page()
    return p, page


def collect_by_scroll(page, extract_js, scrolls, rl, scroll_px=3200, settle_ms=0):
    """在当前页面滚动采集，按 id 去重，连续两轮无新增就停。"""
    if settle_ms:
        page.wait_for_timeout(settle_ms)
    items = []
    known = set()
    stable = 0
    for _ in range(scrolls):
        batch = page.evaluate(extract_js)
        added = 0
        for b in batch:
            i = b.get("id")
            if i and i not in known:
                known.add(i)
                items.append(b)
                added += 1
        page.mouse.wheel(0, scroll_px)
        rl.scroll_pause()
        if added == 0:
            stable += 1
            if stable >= 2:
                break
        else:
            stable = 0
    for b in page.evaluate(extract_js):
        i = b.get("id")
        if i and i not in known:
            known.add(i)
            items.append(b)
    return items


def open_and_collect(page, url, extract_js, scrolls, rl, wait_selector=None, settle_ms=1500):
    """打开页面并滚动采集。返回 (items, err)。"""
    try:
        page.goto(url, wait_until="domcontentloaded", timeout=45000)
    except Exception as e:
        return [], f"打开失败：{type(e).__name__}"
    if wait_selector:
        try:
            page.wait_for_selector(wait_selector, timeout=15000)
        except Exception:
            return [], "页面无内容（可能需要验证，或该页不存在）"
    return collect_by_scroll(page, extract_js, scrolls, rl, settle_ms=settle_ms), None