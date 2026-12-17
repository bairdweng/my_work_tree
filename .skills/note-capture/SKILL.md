---
name: note-capture
description: 在个人加密知识笔记仓库（固定 ~/Desktop/notes）里新建、整理每日笔记并发布到 GitHub Pages 时使用。触发场景：用户说"记个笔记""写篇笔记/文章""把这段整理成笔记""同步笔记""发布笔记""看看笔记""笔记加张图"。仓库里明文放 source/ 永不提交，站点 docs/ 只存 AES 密文 + 阅读器，密码在 .secret（gitignore）。日常只走 ./note.sh new / build / unpack / serve / sync。不用于公开博客（公开技术文章走 rc-site-publisher），不擅自改变加密方案。
---

# note-capture

个人知识笔记：每天产出（技术文章、选品商机、复盘、灵感）落成本地 Markdown，AES 加密后发布到 GitHub Pages，自己看。仓库公开但内容全密文，没密码打不开。

## 仓库位置与结构

固定 `~/Desktop/notes`，每台机器都 clone 到这里。

```
source/          明文笔记 .md（.gitignore，只在本机，永不提交）
docs/            发布站点：index.html + manifest.json + *.enc（密文）+ img/（明文图）
build.mjs        明文 → 密文（node，PBKDF2 + AES-GCM，与浏览器 Web Crypto 同一套）
unpack.mjs       密文 → 明文（换机补笔记，已存在的不覆盖）
note.sh          new / build / unpack / serve / sync
.secret          密码（.gitignore，永不提交）
.salt            加密盐（提交，固定不变，不是秘密）
_template.md     新笔记模板
```

- 线上：https://bairdweng.github.io/notes/ （Pages：main / docs）
- 仓库：https://github.com/bairdweng/notes （public，内容全密文）

## 常用操作

- 新建：`./note.sh new 标题` → 建到 `source/<年>/<日期>-标题.md`，套 `_template.md`
- 发布：`./note.sh sync` → 拉最新 → unpack 新笔记 → build 加密 → commit → push（Pages 约 1 分钟重建）
- 本地预览：`./note.sh serve` → http://localhost:3000 ，输密码
- 只加密不发布：`./note.sh build`
- 换机：clone 到 `~/Desktop/notes` → `printf '%s' 密码 > .secret` → `./note.sh unpack`

## 笔记格式

每篇开头固定：

```
# 标题

- 日期：YYYY-MM-DD
- 类型：商机 / 教程 / 研究 / 复盘 / 灵感
- 标签：xxx, yy
```

正文标准 Markdown，h2 分节。侧边栏按「月」折叠、月内按「天」分组，同一天多篇自动归组。

## 图片

不敏感的图：放 `docs/img/`，md 里写 `![alt](img/文件名)`。**图是明文公开的**，敏感图不要放。大图先 `sips -Z 1600 图.png` 压一下再放。

## 硬规则（必须守住）

1. **明文只在 source/，绝不进 git**；仓库里只允许密文，以及已确认不敏感的明文图。
2. **密码只放 .secret**：不写进任何脚本/文档、不提交、不在回复里回显明文。（前端错误提示为"aj + 数字"，属提示不算泄密）
3. 提交身份用 `bairdweng <bairdweng@users.noreply.github.com>`（本仓库已设）；不要带公司邮箱。
4. 两机同步只走 `./note.sh sync`，同一篇别在两台同时改；换机前先 sync。
5. 改脚本或阅读器后，先 `./note.sh serve` 本地验证，再 sync。
