---
name: xhs-harvest
description: 小红书笔记结构化采集（只采集、不分析）。当需要把小红书的搜索页/笔记详情落成表格数据时使用，触发场景：用户说"抓小红书数据""采集小红书""要标题点赞收藏评论这些字段""按关键词抓笔记""导出小红书笔记 CSV/JSONL""详情页数据也要"。不负责选题、爆款分析、文案生成——采集完由下游处理。
---

# xhs-harvest — 小红书结构化采集（只采集，不分析）

## 执行路径口径（优先级最高）

- **默认用豆包内置浏览器（bib）**按 `browser-scrape-safe` 规范采集：内置浏览器登录态、慢速随机间隔、只抓不互动。
- 下方"调试 Chrome 9222 + playwright 脚本"只是**备选实现**，仅当用户明确要求用本地 Chrome / 调试实例 / 脚本时才启动；不要因为本技能写了本地 CDP 脚本就默认去开本地 Chrome。

## 边界

- **只做采集**：把搜索页卡片 + 笔记详情落成 JSONL / CSV。不做爆款归因、选题建议、标题优化、竞品结论。
- 不做批量无水印下载图片、不刷互动、不模拟发布。视频只记 `video` 直链，不下载。
- 登录态由人在浏览器里维护，脚本不碰账号密码。

## 前置

1. 调试 Chrome 在跑，且里面**已登录小红书**：
   ```bash
   bash .skills/product-research/scripts/start.sh --skip-setup     # 端口 9222
   ```
2. 用带 playwright 的解释器跑（本机是 `~/.reddit-harness/venv/bin/python`）。
3. 脚本位置：`scripts/xhs.py`（仓库副本 `.skills/xhs-harvest/scripts/xhs.py`）。

## 字段 schema（已定稿）

### A. 卡片级（搜索页 / 发现页，一次一页 20–24 条，便宜）

| 字段 | 类型 | 说明 | 必有 |
|---|---|---|---|
| `note_id` | str | 笔记 ID，主键 | ✓ |
| `title` | str | 标题 | ✓ |
| `author` | str | 昵称 | ✓ |
| `publish_text` | str | 页面原样时间文案："1天前" / "09-28" / "编辑于 09-28"（**相对或编辑时间，不是精确发布时间**） | ✓ |
| `like_text` | str | 点赞原样："1" / "1.2万" | ✓ |
| `like_count` | int | 上面转成数字，解析失败为 null | |
| `href` | str | 相对链接，**带 xsec_token**，进详情必须用它 | ✓ |
| `cover` | str | 封面图 URL | |
| `keyword` | str | 来源关键词 | ✓ |

卡片级**没有**收藏 / 评论数 / 正文 / 发布时间 → 要这些必须进详情页。

### B. 详情级（逐篇，1 篇 4–7 秒，贵）

| 字段 | 类型 | 来源 | 说明 |
|---|---|---|---|
| `note_id` | str | 入参 | 主键 |
| `title` | str | `note.title` | |
| `desc` | str | `note.desc` | 正文，话题以 `#xxx[话题]#` 内联 |
| `author` / `author_id` | str | `note.user` | |
| `note_type` | str | `note.type` | `normal` / `video` |
| `publish_time` | int | `note.time` | 毫秒时间戳（**真实发布时间**） |
| `publish_time_iso` | str | 派生 | `YYYY-MM-DD HH:MM` |
| `last_update_time` / `_iso` | int/str | `note.lastUpdateTime` | 编辑时间，卡片上的"编辑于"就是它 |
| `ip_location` | str | `note.ipLocation` | 属地（如"广东"）。**部分笔记该字段为 null，属正常，不要用 DOM 猜** |
| `liked_count` / `_num` | str/int | `note.interactInfo.likedCount` | 原值是字符串，可能空串 |
| `collected_count` / `_num` | str/int | `collectedCount` | 收藏 |
| `comment_count` / `_num` | str/int | `commentCount` | 评论 |
| `share_count` / `_num` | str/int | `shareCount` | 分享 |
| `tags` | list[str] | `note.tagList[].name` | 话题标签 |
| `images_count` | int | `note.imageList` 长度 | 图片数 |
| `video` | str/null | `note.video.media.stream.h264[0].masterUrl` | 视频直链 |
| `url` | str | 落地页去 query | 干净链接 |

数据源统一是页面内嵌状态 `window.__INITIAL_STATE__.note.noteDetailMap[noteId].note`，`_from` 字段标明 `state`（推荐）还是 `dom`（兜底）。

## 命令

```bash
PY=~/.reddit-harness/venv/bin/python
X=".skills/xhs-harvest/scripts/xhs.py"

# 只要卡片（快）
$PY $X search "香奈儿 乐福鞋" --pages 1 --tag 乐福鞋

# 卡片 + 详情一条龙（详情默认按点赞降序取前 N）
$PY $X harvest "香奈儿 乐福鞋" --pages 2 --details 15 --tag 乐福鞋

# 单篇详情：可传裸 note_id（自动回最近 runs 找 token）或完整链接
$PY $X detail 6a69079d000000000f032b32

# 只确保浏览器里有个小红书标签页
$PY $X open
```

参数：`--pages` 建议 ≤3；`--details` 建议 ≤20/次（风控）。

## 落盘

```
data/xhs/runs/<YYYY-MM-DD>_<tag>/
  cards.jsonl    卡片原始（含 href/token）
  notes.jsonl    详情原始
  笔记.csv       卡片+详情合并后的宽表，UTF-8 BOM，Excel 直开
  meta.json      关键词/页数/条数/时间
```

`笔记本.csv` 列固定为：`note_id,title,author,publish_text,like_text,like_count,publish_time_iso,ip_location,liked_count_num,collected_count_num,comment_count_num,share_count_num,tags,images_count,keyword,note_type,url`。

## 新机器自检（换电脑照着跑三行）

```bash
cd ~/Desktop/my_work_tree && ./sync.sh down        # 拉取（含 data 加密包，key 不会在这里）
bash install-skills.sh                          # wipe 模式装 .skills/ 全部技能
bash .skills/product-research/scripts/start.sh --skip-setup
~/.reddit-harness/venv/bin/python .skills/xhs-harvest/scripts/xhs.py open   # 能看到小红书首页即通
```

装好后技能名就是 `xhs-harvest`；`install-skills.sh` 是推平重装，仓库 `.skills/` 里有什么就只留什么，别只往本机 `.user_skills` 里加东西。

## 硬坑（实测，别重踩）

1. **搜索 URL 的 keyword 必须双重编码**：`quote(quote(kw))`，落地 URL 里看到 `%25E9...` 才对。单次编码 = 空页 0 卡片。
2. **走 UI 输入回车会被导向 `search_result_ai`**（AI 搜索变体），不是标准搜索。要标准结果就直接开 URL；探索页唯一可见搜索框是 `textarea#search-input-in-feeds`（`input#search-input` 尺寸为 0）。
3. **详情页不能在 DOM 里数点赞**：页面背后叠着整片 feed，`.like-wrapper .count` 会命中几十个，读到别人的数。必须读 `__INITIAL_STATE__`。
4. **`xsec_token` 必须带**，`/explore/<id>` 裸链打不开（脚本会回 runs 里找）。
5. `interactInfo` 的计数是字符串且可能为 `""`；`万` 单位要换算。
6. 卡片时间是"编辑于"或相对时间，**精确发布时间只在详情里**。
7. `ip_location` 并非每篇都有，null 是正常值。
8. 节奏：翻页滚动间 2–4 秒，详情间 4–7 秒；出现登录跳转或验证页脚本会退出，人工处理后再跑。
