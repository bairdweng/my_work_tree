---
name: product-research
description: 用带登录态的真实浏览器做数据采集与选品研究。触发场景：用户说"帮我抓 RC / 抓 SCX30 / 抓数据 / 开一下浏览器 / 登录好了 / 起个浏览器 / 帮我找选品 / 这个品有没有机会 / 跑一轮看看"，或"分析这批数据"。scripts/start.sh 自检环境并启动带 --remote-debugging-port 的 Chrome 实例（复用已登录 profile 副本）；scripts/harvest.py 是统一抓取入口，站点差异由 scripts/sites/<站名>.py 适配器承担，已实现 reddit（滚动真实页面 + 读 DOM，不走被封的 .json）和 ebay（美区在架 + 近 30 天已售；加 --details 会打开 item 页取单链接真实成交件数，配合四指标判据做选品）。数据按"一次任务一个 run 目录"落盘，跨任务去重靠 index/posts.jsonl 全局索引，结论一律写进 runs/<run_id>/线索.md（一次任务一份，不做跨任务总账）。只读浏览，不自动登录、不发帖、不评论、不点赞。
---

# product-research · 选品研究

## 执行路径口径（优先级最高）

- **默认用豆包内置浏览器（bib）**按 `browser-scrape-safe` 规范采集；内置浏览器保留登录态，慢速随机间隔、只抓不互动。
- 本技能的本地 Chrome 调试实例（`start.sh` / `open_chrome_debug.sh` / `harvest.py`，9222 端口）只是**备选实现**，仅当用户明确要求用本地 Chrome / 调试实例 / 脚本时才启动。不要因为脚本写了本地 CDP 就默认去开 Chrome。

## 能力边界

**已实现**：

1. 环境自检 + 启动带调试端口的 Chrome + 复用登录态 + 自动收掉上一次实例。
2. Reddit 抓取（板块 top/new、真实滚动、DOM 解析、全局去重、任务快照）。
3. 读取用户订阅的板块（走 `old.reddit.com/subreddits/mine/`，新版页面是 JS 空壳抓不到）。
4. eBay 美区抓取：在架（供给）+ 已售（需求），每页 240 条，自动解析价格、销量、卖家、成交日期。
5. eBay item 页详情（`--details`）：抓单链接真实已售件数、库存、卖家总销量——选品判断的唯一可信依据。

**未实现**：Amazon 适配器；自动写结论（结论由 agent 读数据后撰写）。

## 架构：通用能力 / 站点差异分离

```
scripts/
├── start.sh / setup.sh / open_chrome_debug.sh   环境与浏览器
├── harvest.py          统一入口，只管调度（参数解析、开页循环、限流、索引、落库）
├── common.py           站点无关能力（CDP 连接、滚动采集、RateLimiter、全局索引、目录）
└── sites/
    ├── reddit.py       Reddit 适配器：板块清单、开哪些页、DOM 抽取、字段映射
    ├── ebay.py         eBay 适配器：搜索 URL 拼装、卡片文本解析、需求/供给字段
    └── _template.py    新站模板（harvest.py 忽略 _ 开头的文件）
```

加新站点**不改 harvest.py**，只加一个 `sites/xxx.py`。契约在 `_template.py` 顶部注释里，必须提供：`SITE`、`PRESETS`、`PAGE_DELAY`、`SCROLL_WAIT`、`MAX_PAGES`、`WAIT_SELECTOR`、`EXTRACT_JS`、`plan()`、`normalize()`；可选 `fetch_details()`、`list_subscribed()`。

## 抓取命令

```bash
# 前提：浏览器已启动（bash .skills/product-research/scripts/start.sh）
PY=~/.reddit-harness/venv/bin/python
S=.skills/product-research/scripts

$PY $S/harvest.py --site reddit --preset rc            # 抓 RC 六个板块
$PY $S/harvest.py --site reddit --preset micro         # 抓微缩爬车 SCX24/fcx18/scx30
$PY $S/harvest.py --site reddit --preset rc --comments # 额外抓高互动帖评论
$PY $S/harvest.py --site reddit --subs rccars,rcdrift --sorts top
$PY $S/harvest.py --site reddit --list-subs            # 看我订阅了哪些板块
$PY $S/harvest.py --site reddit --sync-subs            # 订阅写入 subs.json
$PY $S/harvest.py --site reddit --preset rc --dry-run  # 只看计划
```

预设（`sites/reddit.py` 里）：`rc` / `micro` / `drift` / `maker`。

### eBay 专用

```bash
$PY $S/harvest.py --site ebay --preset rc --tag ebay-rc            # 美区 rc car parts，在架+已售
$PY $S/harvest.py --site ebay --subs "ebay.com|tamiya parts" --sorts active,sold
$PY $S/harvest.py --site ebay --subs "ebay.com|arrma grom|ebay.com|tamiya tt02"  # 多词合并
$PY $S/harvest.py --site ebay --preset rc3                        # 美英德三站（英德已售页多半打不开）

# ★ 做选品判断必须加 --details：多开 15 个 item 页，拿真实成交件数
$PY $S/harvest.py --site ebay --subs "ebay.com|clod buster aluminum parts" --sorts active,sold --details --tag ebay-clod-alum
```

- 对象格式固定为 `<域名>|<关键词>`，如 `ebay.com|rc car parts`；域名不带 `https://`
- 渠道：`active` = 在架（供给面），`sold` = 已售（需求面，近 30 天）
- 一律 `LH_ItemCondition=1000` 只要全新品，`_ipg=240` 一页 240 条
- **已售页强制登录**：没登录会被踢到 `signin.ebay.com`，报"页面无内容"。用小号登，别用卖家主号
- **价格会被本地化成人民币**（按访问 IP），三站同币种反而方便比价；写报告时按 7.1 折算美元并提示汇率加价
- 美站 DOM 是 `li.s-card`，英德站是 `ul.srp-results li[data-viewport]`，适配器已同时兼容
- 单个宽词跑 2 页约 1 分钟；5 个词约 5 分钟，属安全量级

**目录命名**：`<日期>_<tag>`，tag 默认取 preset 名；用 `--subs` 时自动取板块名（单个 `arduino`，多个 `arduino-and1`），也可 `--tag` 手动指定。同名任务重复跑自动加 `-2`、`-3`，**一次任务严格一个目录，绝不追加合并**。

```bash
$PY $S/harvest.py --site reddit --subs arduino --tag arduino-diy   # 手动命名
$PY $S/harvest.py --site reddit --subs esp32                      # → 2026-12-09_esp32
```

## eBay 选品方法论（必读，别再用 listing 条数下判断）

**根本教训**：listing 条数不等于成交量。同一个词，宽词 `arrma grom` 会告诉你"舵机保护在架 6 条"，窄词 `grom servo saver` 告诉你"在架 180 条"——差 30 倍。任何"供不应求"的结论，必须来自 item 页上的已售件数，不是列表页条数。

### 流程：四段漏斗

1. **关键词**：与用户对话确认（用户熟悉的车/品类），不自己臆造。
2. **粗筛**：列表页看"在架/已售比"。`已售 ≥ 在架` 说明供给真空，`在架 ≥ 3× 已售` 说明供给过剩。
3. **精验**：`--details` 开 item 页，拿单链接的 `detail_sold`（已售件数）、`stock`（库存）、`seller_total`（卖家总销量）。
4. **判定**：过四指标才算机会，缺一项都要在报告里写明没过。

### 四指标

| 指标 | 阈值 | 含义 |
| --- | --- | --- |
| 单链接已售件数 | ≥15 | 有真实成交，不是挂着的 |
| 有成交链接占比 | ≥30% | 不是只有个别链接偶然卖出 |
| 头部卖家体量 | <5 万 | 大店没进来，给我们留了位置 |
| 白牌已售占比 | ≥20% | 买家不认品牌，白牌能进 |

### 两条口径（踩过的坑，必须遵守）

1. **白牌占比按品类子集算，不按整词算。** 真实案例：`tamiya bruiser parts` 整词白牌只占 10%，看着没戏；但把范围收到"铝制升级件"子集，白牌占 82%，四条链接卖出 42/29/22/20 件。按整词算会把真机会否掉。
2. **关键词必须带车型锚点 + 减词。** 单独用车型名（`bullhead`）eBay 走宽匹配，一次跑出来 60% 是 Traxxas/HPI/Kyosho、还有 Casio G-Shock 手表和山地车避震。写成 `tamiya clodbuster aluminum -casio -watch -bike -traxxas -slash`。

### 副指标：在架/已售比

比单看条数快。实测：Clod Buster 整词 209:38（5:1，供给过剩），`clod buster aluminum parts` 11:162（1:15，供给真空）。一眼能定位机会落在哪个词上。

### 详情字段

`extra` 里由 `fetch_details()` 写入：`detail_sold`、`stock`、`seller_total`、`watchers`、`detail_ok`。选取规则：eBay 按"在架取关注数 TOP、已售取销量 TOP"混合取 15 条（Reddit 仍按 `score + 评论×3`）。详情页**不占**列表页的 12 页限额，会单独加配额。

> 注意：`detail_sold` 为 `None` 时可能是"0 件"也可能是"页面没解析到"，报告里要写明无法区分，别当成 0。

## 去重机制

- 身份 = `"<site>:<原始id>"`，如 `reddit:1rr5j9p`。
- 全局索引 `index/posts.jsonl` 是唯一定罪标准；**不看目录**。
- 新帖 → 写进本次 `runs/<run_id>/posts.jsonl` + 追加索引；老帖 → 不进 run 目录，只更新索引的 `hits`、`last_run`、`score_history`。
- run 内（top 与 new 撞同一帖）按 id 直接去重，不算重复出现；只有跨 run 才 `hits+1`。
- 分数留历史：老帖涨分是选品里最值钱的信号，别丢。

## 数据目录与线索文档

```
data/product-research/
├── subs.json                   关注的板块（--sync-subs 写入）
├── index/posts.jsonl           全局帖子索引（去重依据）
├── runs/2026-12-09_rc/         一次任务一个目录（同名任务自动加 -2、-3，不覆盖）
│   ├── raw/<板块>_<排序>.json   原始抓取（证据）
│   ├── posts.jsonl             本次新增的帖子
│   ├── meta.json               参数与统计
│   └── 线索.md                 ★ 本次任务的线索文档（脚本生成骨架，agent 填内容）
└── _archive/                   30 天以上 raw 压缩归档
```

**硬规则：一次任务 = 一个 run 目录 = 一份 `runs/<run_id>/线索.md`，全部结论写在这份文档里。**

- **不做总账**：不在 `data/product-research/` 根目录维护 `产品线索.md` 之类的跨任务汇总文件，也不要新建任何跨任务索引文档。
- 要看历史线索，就按 run 目录逐个看；跨任务去重和"重复出现"只看 `index/posts.jsonl`（`hits` / `score_history`）。
- 编号在单份文档内自成体系（`<批次前缀>-<序号>`，如 `R3-1`），不需要全局唯一。
- 用户明确表示过根目录的汇总文档是多余产物，会手动删掉，别再生成。

每次抓完的收尾动作：

1. 读 `runs/<run_id>/线索.md` 里脚本生成的高分帖子清单；
2. 筛出带采购/缺口信号的，按 `评分 / 需求原话 / 出现情况 / 现状替代 / 建议方向 / 下一步验证` 六段补写进这份文档；
3. 结束。不写总账、不改其它 run 的文档。

跑抓取时脚本会自动生成骨架，即使还没来得及分析，任务目录里也一定有一份 `线索.md`。

## 封控节奏

- Reddit：两个页面之间停 4–7 秒随机，滚动停 1.2–2 秒，单轮最多 40 页；一轮 RC 全量 12 页约 5 分钟，等于正常人翻半小时。
- **同一板块不要 24 小时内重复跑**，这是真正会触发风控的动作。
- `.json` 接口按 IP 封（403 "blocked by network security"），HTML 正常 → 一律走页面 + DOM。
- 新站点先在 `_template.py` 里把 `PAGE_DELAY` 调大（Amazon 建议 8–15 秒）。
- eBay：页间停 6–9 秒，滚动 1.2–2.2 秒，单轮最多 12 页（**列表页**；`--details` 的详情页另加配额，不再挤占）；**已售页要登录**，新注册小号头几天有验证码风险，别连跑。

## 启动浏览器

在**终端**里跑，不要 sudo：

```bash
bash .skills/product-research/scripts/start.sh --skip-setup
```

**默认加 `--skip-setup`**：浏览器和数据目录都是好的，自检只会浪费时间；在受限环境里（家目录不可写）自检还可能直接失败。要装依赖时才省略它。

- `start.sh` 自检失败不再 `exit`，只会打印警告并继续启动浏览器
- `setup.sh` 只在 `import playwright` 失败时才重建 venv；Python 版本更新只提示，不动现有环境
- 环境报错先做**只读验证**再动手：`~/.reddit-harness/venv/bin/python -c "import playwright"`，这条能过就不要碰 venv
- 家目录 / 系统目录的写操作、任何 `rm -rf`，先跟用户说明再执行

变体：`start.sh 2`（第 2 个 Chrome 资料）、`--reset`（重拷 profile）、`PORT=9223`、`open_chrome_debug.sh --list | --stop`。

## 故障排查

| 现象 | 处理 |
| --- | --- |
| 读不到 Chrome 配置目录 | 系统设置 → 隐私与安全性 → 完全磁盘访问权限 → 加终端 → Cmd+Q 重开 |
| 端口被占用 | `PORT=9223 bash start.sh` |
| 启动后要求重新登录 | 在该窗口登一次，之后复用；别用 `--reset` |
| 抓到 0 条 | 先 `--dry-run` 看 URL；再确认板块名大小写（SCX24 大写）；页面可能要验证 |
| 索引数字不涨 | 正常，说明都是老帖；看 `hits` 是否在涨 |
| `[中止] 达到单轮页面上限 12` | 详情抓取曾与列表页共用计数器（已修）；若复现，检查 `rl.max_pages` 是否在详情循环前加了配额 |
| 详情 `detail_sold` 全是空 | 页面文案变了。`sites/ebay.py` 里 `D_ITEM_SOLD_RE` 认「已售出 N 件」，先拿单个 URL 单测正则再整跑 |