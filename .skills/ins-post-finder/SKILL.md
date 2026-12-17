---
name: ins-post-finder
description: 用带登录态的 Chrome 静默检索 Instagram 帖子，只输出帖子列表（日期/账号/链接/文案），不下载图片。触发场景：用户说"去 ins 找几张图""看看 ins 上谁在发这个""搜一下 ins 有没有人发这款""ins 上最新的帖子"。需要登录时用 login 子命令开一次可见窗口，之后全部后台静默执行，不抢焦点、不弹窗。
---

# ins-post-finder · Instagram 帖子检索

## 能力边界

**做**：按话题标签或关键词搜 Instagram，返回按日期倒序的帖子列表（链接 + 日期 + 可选账号/文案）。不下载图片，用户自己去原帖右键保存。

**不做**：抓私密账号、抓限时动态、批量下载、自动点赞关注评论。

## 命令

```bash
PY=~/.reddit-harness/venv/bin/python
S=.skills/ins-post-finder/scripts

$PY $S/ig.py search --tag chanelloafers --limit 20
$PY $S/ig.py search --q "chanel quilted loafers" --limit 15
$PY $S/ig.py search --tag chanelloafers --detail 8     # 补账号和文案（更慢）
$PY $S/ig.py search --q "chanel loafers" --json        # 给下游程序用
$PY $S/ig.py login                                     # 只在登录态失效时用
```

## 静默机制（重点）

1. 先探测 `127.0.0.1:9222`；已在跑就直接复用，不会新开窗口。
2. 没在跑时用 `open -gj` 启动 Chrome，**不激活应用**，并把窗口放到 `--window-position=-3000,-3000`，屏幕上什么都看不到。
3. 页面在后台标签里创建，跑完 `page.close()`，不留痕迹。
4. 只有 `login` 子命令会开可见窗口，且只在登录态失效时需要。

## 登录态

- 存在 `~/.chrome-debug-profile`，和 product-research 共用同一份 profile。
- 失效表现：脚本报"未登录：先跑一次 python ig.py login"。
- 登录一次长期有效；不要用 `--reset` 重拷 profile，会清掉登录态。

## 日期怎么来

- 优先读封面图 `alt` 里的 "on November 22, 2026"；
- 没有就用帖子短码反算（Instagram 短码 → media id → 时间戳，`(id>>23)+1314220021721`），误差不超过秒级。
- 这个办法不需要打开每条帖子，快；加 `--detail` 时才逐条取精确时间。

## 出错处理

| 现象 | 处理 |
| --- | --- |
| Chrome 起不来 | 确认装了 Google Chrome；`IG_PORT=9223` 换端口 |
| 报未登录 | `python ig.py login`，登完直接再跑 search |
| 结果只有几条 | 标签页本身帖子少；换 `--q` 关键词搜，或加 `--scrolls 10` |
| 全是无关内容 | Instagram 的标签页混了推荐位，用 `--q` 指定更精确的词 |
