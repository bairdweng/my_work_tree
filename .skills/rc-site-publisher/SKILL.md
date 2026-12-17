---
name: rc-site-publisher
description: 把 my_work_tree 里已定稿的 RC 技术教程文章发布到 rc_drift_parts 站点仓库（GitHub Pages）。触发场景：用户对已生成的定稿说"发布到 Git / 上线这篇 / 导出到站点 / 转正发布"。流程：定位站点仓库（远端 URL 锚定，本地缺失则 clone），按站点源码约定导出 frontmatter、分类、SEO 字段与图片落位，先生成 draft 草稿；用户明确转正后才改 draft、提交并 push 到 main 触发 CI 部署。只读源定稿，不新增事实；不自动发布，不替用户做转正决定。
---

# rc-site-publisher · 站点稿件发布

## 职责边界（先分清两个 skill）

- `rc-article-writer`：看图 → 产出 my_work_tree 里的英文定稿 `article.en.md`、中文翻译 `article.zh.md`、水印成品图。**本 skill 的上游。**
- `rc-site-publisher`（本 skill）：消费已定稿的英文稿，转换并发布到 `rc_drift_parts` 站点仓库。不写稿、不补参数、不改技术结论。

源稿在 my_work_tree 工作树，站点仓库是独立 git、在工作树外；两者不互相跟踪。

## 输入与产出

**输入**：my_work_tree 中已定稿目录

```
data/rc/eb/articles/<slug>/
├── article.en.md   英文定稿（唯一事实来源）
├── article.zh.md   中文翻译（不进站点）
└── images/         水印成品图
```

**产出（站点仓库内）**：

```
data/guides/<slug>.md
public/static/images/articles/<slug>-image-1.<ext>
public/static/images/articles/<slug>-image-2.<ext>
...
```

## 两阶段流程

### 阶段 A · 导出草稿（draft，不发布）

触发：定稿已完成，用户要求导出 / 准备发布。

1. 按 `references/publish-flow.md` 的三级回退定位站点仓库（环境变量 `RC_SITE_REPO` → `~/projects/rc_drift_parts` → 按远端 URL 校验 → 缺失则 clone）。
2. 发布前检查：分支 `main`、与 `origin/main` 关系、无关未提交改动。
3. 读 `article.en.md` 与 `images/`，按 `references/site-conventions.md` 生成站点稿：
   - 填 frontmatter（schema 真消费字段 + 对齐存量的遗留 SEO 字段）。
   - 图片复制并重命名落位；正文图路径改写为 `/static/images/articles/...`。
   - 新稿 `draft: true`。
4. **不 commit、不 push、不跑构建**；回报站点稿路径、图片清单、draft 状态，等用户 review。

### 阶段 B · 转正发布（必须有明确指令）

触发：用户明确说"发布 / 上线 / 转正 / push 到 Git"。

1. 复核站点稿与源定稿一致、图片齐全、必填 frontmatter 无缺。
2. `draft: false`，补 `lastmod`。
3. 只暂存本文章文件，`feat:` 提交，`git push origin main`。
4. push main 触发 GitHub Pages CI；回报 commit hash 与 CI 触发情况。CI 失败读日志反馈，不擅自 force push。

## 硬约束

- 事实只来自 `article.en.md`；读不出的车型 / 参数留空或稳妥表述，不猜测、不补写。
- 站点正文全英文；中文稿不进站点仓库。
- 不加价格、店铺 / eBay 链接、购买引导、社交导流、极限词。
- 未收到转正指令，保持 draft，不提交、不推送。
- 只动本文章文件；不删其他文章 / 图片，不改站点源码与配置。
- 源稿要改时回到 my_work_tree 改稿流程，双语同步后再重新导出；不在站点稿上直接改事实。

## 参考文件

- `references/site-conventions.md`：frontmatter 字段表、tags 词库、category 取值、图片命名、SEO 机制、内容口径（改站点源码后需核对）。
- `references/publish-flow.md`：仓库定位三级回退、发布前检查、导出与转正步骤、git / CI 命令、边界禁止项。
