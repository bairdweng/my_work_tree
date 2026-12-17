# rc_drift_parts 站点稿件约定（源码实测）

依据仓库 `contentlayer.config.ts`、`app/guides/[...slug]/page.tsx`、`app/sitemap.ts`、存量 `data/guides/*.md` 整理。改动站点源码后须回头核对本文件。

## 一、内容落位

| 项 | 规则 |
|---|---|
| 文章文件 | `data/guides/<slug>.md`（纯 markdown；用到 MDX 组件才用 `.mdx`，本站新稿一律 `.md`） |
| slug | 英文小写、连字符分词；配件类以 `-guide` 结尾，例 `aluminum-servo-mount-set-guide` |
| 图片目录 | `public/static/images/articles/` |
| 图片命名 | `<slug>-image-N.<ext>`，N 从 1 起顺序编号 |
| 正文图路径 | `![English alt](/static/images/articles/<slug>-image-1.webp)`，**不带 `public` 前缀** |
| 图片扩展名 | 沿用源稿格式；存量以 webp 为主（77 webp / 2 png），不擅自转格式 |
| 主图 | 第 1 张图 |

## 二、Frontmatter 字段分两类

### A. Contentlayer schema 真正声明、页面真正消费

定义在 `contentlayer.config.ts` 的 `Blog` 类型：

| 字段 | 类型 | 必填 | 写法约定 |
|---|---|---|---|
| `title` | string | 是 | 英文 H1 风格标题，单引号包裹 |
| `date` | date | 是 | `YYYY-MM-DD`，取导出当天 |
| `tags` | list<string> | 否，默认 `[]` | 从下方标签词库选 1–2 个 |
| `lastmod` | date | 否 | 转正或大改时补 |
| `draft` | boolean | 否 | 新稿一律 `true`；生产构建 / 列表 / sitemap 过滤，review 通过后才改 `false` |
| `summary` | string | 否 | 1–2 句英文摘要，SEO 与 OG description 用；与 `description` 口径一致 |
| `images` | json | 否 | 主图数组；OG 图取 `images[0]`。**schema 真消费这个字段，必须写** |
| `authors` | list<string> | 否 | 填 `data/authors/` 下 slug：`default`、`sparrowhawk`；缺省回退 `default` |
| `layout` | string | 否 | 缺省走 `PostLayout`，不写 |
| `bibliography` / `canonicalUrl` | string | 否 | 本站暂不用，不写 |

### B. 遗留扩展字段（schema 未声明、前端 0 消费，对齐存量供 SEO 回填）

| 字段 | 写法约定 |
|---|---|
| `description` | 英文 SEO 描述 1–2 句，口径同 `summary` |
| `category` | 从下方存量取值选一个（前端列表不按它过滤，仅回填） |
| `image` | 主图单数路径 `/static/images/articles/<slug>-image-1.<ext>`，对齐存量；与 `images[0]` 保持一致 |
| `keywords` | 逗号分隔英文关键词串，不堆无关热词 |
| `models` | 小写连字符车型 slug 数组；无可确认车型留 `[]` |
| `compatibleModels` | 车型显示名数组；图读不出适配车型留 `[]`，不硬凑 |
| `partIds` | 商品库 ID 数组；无映射时不写该字段 |

**明确不写**：旧 `author`（字符串，已被 `authors` 数组取代）、`readingTime`、`featured`——当前模板不读取。

## 三、标签词库（tags 只能从这里取）

| 标签 | 适用内容 |
|---|---|
| `beginner-guides` | 入门科普、基础概念、新手选型 |
| `performance-upgrades` | 升级件、性能强化、改装配件 |
| `electronics-tuning` | 电调、舵机、陀螺仪、电机、电池、接收机等电子件与调校 |
| `suspension-setup` | 悬挂、减震、轮胎、轮毂、转向几何等底盘设定 |
| `maintenance-care` | 保养、维护、故障排查、耐用性 |

一篇 1–2 个；跨类时主类在前。

## 四、category 存量取值（对齐存量，选一个）

- `Upgrades & Mods`
- `Setup & Tuning`
- `Parts & Accessories`
- `Electronics`
- `Maintenance & Repairs`
- `Getting Started`
- `Comparison Guides`
- `Product Reviews`
- `Tips & Tricks`
- `Stabilizers & Controllers`

## 五、authors 取值

- `default` → 站点作者 `RC Drift Expert`
- `sparrowhawk`
- 新稿缺省填 `authors: ['default']`。

## 六、SEO 机制（源码实测，决定字段怎么填）

- `generateMetadata`（`app/guides/[...slug]/page.tsx`）：
  - 标题 ← `post.title`
  - description / OG description / Twitter description ← `post.summary`
  - OG 图 ← `post.images[0]`；无 `images` 回退 `siteMetadata.socialBanner`
  - 作者 ← `post.authors` 解析出的作者名，缺省 `siteMetadata.author`
- 结构化数据 `BlogPosting`：`headline=title`、`datePublished=date`、`dateModified=lastmod || date`、`description=summary`、`image=images[0]`。
- `app/sitemap.ts`：`.filter((post) => !post.draft)`，draft 不进 sitemap。
- 站点元信息：`siteUrl https://rcdriftparts.com`，`language en-us`。

## 七、内容口径（沿用源稿定稿，publisher 不新增事实）

- 站点正文全英文；中文稿仅在 my_work_tree 供审阅，不进站点仓库。
- 不编造图片看不出的参数、材质、认证、适配关系；车型读不出就留空数组。
- 纯技术：不写价格、库存、促销、运费、保修、店铺链接、eBay 导流、购买引导、`Shop Related Products` 段。
- 品牌 / 车型只作兼容说明（`for X` / `Compatible with X`），不写未授权背书、`Genuine / OEM`。
- 性能表述留余地：`helps / can improve / designed to`，不写无实测支撑的数字承诺与极限词（best / ultimate / #1 / perfect）。
- 源稿已定稿，publisher 只做格式转换与字段填充；发现事实缺口在对话里反馈，不在站点稿里补猜测。
