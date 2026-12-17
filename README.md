# my_work_tree

工作仓库。放技能（Skill）、选品研究数据和电商素材。

## 技能（.skills/）

规范三条：

1. 一个技能一个目录：`.skills/<名字>/SKILL.md`，没有 `SKILL.md` 的目录不会被安装；
2. 名字用小写英文加连字符（如 `product-research`）。改名等于新建，旧的那个会被自动清掉；
3. 不要在技能目录里手写 `.installed-by`，那是安装时生成的。

### 安装到本机

```bash
./install-skills.sh               # 默认：推平重装（带本仓库标识的旧副本全删，再装仓库里的）
./install-skills.sh --dry-run     # 只打印会删什么、装什么，不写盘
./install-skills.sh --force       # 连"属于别的仓库的同名技能"也覆盖
./install-skills.sh --incremental # 只覆盖同名，不删除任何东西
```

覆盖规则（按优先级）：

| 本机那个同名目录 | 处理 |
| --- | --- |
| 标记里是本仓库 UUID | 删掉重装 |
| 没有标记 | **直接覆盖**（视为本仓库旧副本） |
| 标记里是别的仓库 | 跳过，除非 `--force` |
| 名字不在仓库里 | 本仓库装过的删掉；其他保留 |

装完要重开一轮会话，技能列表才会刷新。

### 归属标识

仓库根 `.skillrepo-id` 是本仓库唯一 id（UUID），**创建后不要改**，也别加进 `.gitignore`（要跟着仓库同步）。

安装时给每个技能目录写 `.installed-by`，内容是 `repo-id` + `repo-path`。判断"是不是我们的"只看 `repo-id`，所以换机器、换用户名、换目录都不影响，`repo-path` 只是备注。

**新技能不用手动加标识** —— 放进 `.skills/`，装一次就自动带上。

### 加新网站抓取

见 `.skills/product-research/SKILL.md`：复制 `scripts/sites/_template.py`，实现模板要求的字段即可，主流程不用动。

## 数据

`data/` 随 `./sync.sh up` 一起快照同步，只忽略 `.DS_Store` 和 `*.tmp`。

## 同步

```bash
./sync.sh up     # 本地 -> Git（压成单个提交强推）
./sync.sh down   # Git -> 本地
```

不要用 `git push` / `git pull`。