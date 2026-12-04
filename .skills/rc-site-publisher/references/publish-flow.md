# 发布流程与仓库定位

## 一、站点仓库定位（三级回退）

唯一硬锚点是远端地址；本地路径不写死进文章或脚本。

- 远端：`git@github.com:bairdweng/rc_drift_parts.git`
- 默认本地路径：`~/projects/rc_drift_parts`
- 覆盖：环境变量 `RC_SITE_REPO` 指定其他路径

定位顺序：

1. `RC_SITE_REPO` 非空 → 用该路径。
2. 否则用 `~/projects/rc_drift_parts`。
3. 候选路径存在时，读 `<repo>/.git/config`，校验 `origin` URL 等于上面的远端；不一致视为未找到（目录名撞车不采信）。
4. 不存在或校验不过 → clone：

```bash
mkdir -p ~/projects
git clone git@github.com:bairdweng/rc_drift_parts.git ~/projects/rc_drift_parts
```

跨机器只认远端：路径不同没关系，按 URL 校验；本地无副本就从远端拉。

## 二、发布前检查（在站点仓库内）

- 当前分支必须是 `main`。
- `git fetch --quiet origin` 后比对 `main` 与 `origin/main`；本地落后先提示，不强行基于旧代码提交。
- 工作区若有与本文章无关的未提交改动，先提示用户，不混入本次提交。
- `.agents/`、`.reviews/` 是本地未跟踪目录，**不纳入提交**。

## 三、阶段 A：导出站点草稿（draft，不发布）

触发：源稿已定稿，用户要求"导出到站点 / 生成站点稿 / 准备发布"。

源稿位置（my_work_tree 工作树，相对仓库根）：

```
data/rc/eb/articles/<slug>/
├── article.en.md     英文定稿（导出唯一事实来源）
├── article.zh.md     中文翻译（不进站点，仅审阅）
└── images/           水印成品图
```

动作：

1. 读 `article.en.md` 正文与 `images/` 清单。
2. 在站点仓库生成 `data/guides/<slug>.md`：
   - frontmatter 按 `site-conventions.md` 填写；新稿 `draft: true`。
   - 正文保留英文定稿内容；不增删事实，不改技术结论。
3. 图片复制到 `public/static/images/articles/<slug>-image-N.<ext>`，编号按源稿 `images/` 顺序重排；扩展名沿用。
4. 正文图片引用从源稿相对路径改写成站点绝对路径 `/static/images/articles/<slug>-image-N.<ext>`；alt 保留英文实物描述。
5. `summary` / `description` / `keywords` 从标题与引言提炼，不引入正文没有的新参数或车型。

导出后**不 `git add`、不 commit、不 push、不跑 `next build` / `next dev`**。回报：站点稿路径、图片清单、draft 状态。

## 四、阶段 B：转正发布（用户明确说"发布 / 上线 / 转正"后才执行）

前置：用户已 review 站点稿并明确给出转正指令。

1. 复核站点稿与源定稿一致；图片齐全、路径可解析；frontmatter 必填项无缺。
2. 把 `draft: true` 改为 `draft: false`（或删除该字段），补 `lastmod: 'YYYY-MM-DD'`。
3. 仅暂存本文章相关文件：

```bash
git add data/guides/<slug>.md
git add public/static/images/articles/<slug>-image-*
```

4. 提交（新增文章用 `feat`，沿用存量中英混合风格）：

```bash
git commit -m "feat: add <slug> guide"
# 或沿用存量中文："添加 <主题> 指南文章"
```

5. 推送：

```bash
git push origin main
```

6. `push` 到 `main` 触发 `.github/workflows/pages.yml`：`yarn` → `yarn build`（EXPORT=1, UNOPTIMIZED=1）→ GitHub Pages 部署。
7. 回报：commit hash、分支、CI 已触发。CI 失败时读 Actions 日志反馈原因，不擅自 force push 或改站点源码重试。

## 五、边界与禁止项

- 只操作本文章对应的文章文件与图片；不删其他文章、不删其他图片、不动站点源码与配置。
- 站点仓库不写中文稿、不写 review 清单 / `.reviews/` 对照稿；审阅在 my_work_tree 完成。
- 不加店铺 / eBay 链接、购买引导、社交导流。
- 未收到转正指令前，保持 `draft: true`，不提交、不推送。
- 不在站点仓库里改源稿；源稿改动回到 my_work_tree 走 `rc-article-writer` 改稿流程，双语同步后再重新导出。
- pre-commit 挂了 `lint-staged`：`md/mdx/json/css` 过 `prettier --write`，提交时若被格式化属正常，不要回退格式化结果。
