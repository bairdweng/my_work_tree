---
name: ebay-api
description: 用 eBay 官方 REST API 查商品、看行情、做选品，以及处理 eBay OAuth 授权与 token 维护。触发场景：用户说“用 eBay API 查一下这个品”“看看 eBay 上卖多少钱”“帮我选品/看竞品价格/看同类 listing”“查我店铺有哪些分类”“eBay 授权过期了/拿不到 token/API 报 401”等。覆盖 Browse API（公开在售商品搜索与单品详情）、Stores API（店铺分类），以及完整的 OAuth 授权与 refresh token 续期流程。
---

# eBay API

## 先跑通一条命令

```bash
python3 scripts/ebay.py search "SCX24 tire" --limit 20
```

能出结果说明应用级 token 正常，`~/.ebay-api/ebay.json` 里的 appid / certid 是对的。

## 凭证放哪（脚本会自动找）

唯一真源在仓库里：

```
my_work_tree/secrets/ebay_key/
├── ebay.json     # devid / appid / certid / runame / siteid，另含 sandbox 段
└── oauth.json    # 用户级 refresh token 备份
```

查找顺序，第一个能用就用：

1. 环境变量 `EBAY_KEY_FILE`（**目录**或 `ebay.json` 文件都能用，后者会读同目录下的 `oauth.json`）
2. `~/.ebay-api/ebay.json`（本机缓存；`app_token.json` 也写在这里）
3. 从当前工作目录向上找 `secrets/ebay_key/ebay.json`，兜底 `~/Desktop/my_work_tree/secrets/ebay_key/ebay.json`

**缓存目录可以用 `EBAY_API_HOME` 改**（默认 `~/.ebay-api`）。在沙箱 / 受限环境里跑不通时，指到一个可写目录即可，不用改 `HOME`：

```bash
export EBAY_API_HOME="$PWD/.ebay-cache"
export EBAY_KEY_FILE=~/Desktop/my_work_tree/secrets/ebay_key
```

token 同理：先 `~/.ebay-api/oauth.json`，没有就用 `secrets/ebay_key/oauth.json`。**所以新电脑只要 `./sync.sh down` 拉代码，首次跑脚本会自动解开 secrets/（密码在 .vaultpass），直接能用，不用重新授权。**

`python3 scripts/ebay.py where` 打印实际用的是哪份凭证（certid 只显示首尾）。

`data/` 本地是明文，进 git 的只有 AES 加密包 `data.enc.tar.gz`（`.gitignore` 已排除 `data/`），远端看不到明文凭证。

## 什么时候需要哪种 token

| 要做什么 | 用哪种 token | 需要用户登录吗 |
|---|---|---|
| 搜商品、看竞品、查单品详情、选品 | **应用级**（client_credentials） | 不需要，脚本自动取、自动缓存到 `~/.ebay-api/app_token.json` |
| 读店铺分类、卖家侧接口（inventory 等） | **用户级**（refresh token） | 需要，一次授权管 18 个月，之后自动续 |

绝大多数“帮我查商品”的需求只用应用级 token，直接调 `search` / `item`，不要折腾授权。只有 `cats` 这类卖家侧命令会去读 `~/.ebay-api/oauth.json`。

## 选品常用招式

```bash
# 关键词 + 价格带 + 按价格降序
python3 scripts/ebay.py search "1/10 crawler tire" --min 15 --max 60 --sort -price --limit 50

# 只看某个卖家的（自家或竞品），必须带关键词
python3 scripts/ebay.py search "tire" --seller yourrcstore --limit 50

# 翻页取更多，落成 CSV 再分析
python3 scripts/ebay.py search "SCX24 parts" --limit 200 --pages 3 --csv /tmp/scx24.csv

# 单条商品的完整信息（含 localizedAspects、运费、退货、类目路径）
python3 scripts/ebay.py item 366033392967
```

读结果的要点：

- `total` 是该关键词的**在售总量**，判断这个品挤不挤就看它。
- 结果里**没有销量/已售数量**。eBay 只有 Marketplace Insights API 能给成交数据，且需要单独申请资格，普通 keyset 拿不到。要估销量只能靠 feedback 增量、网页上的 `sold` 字样或第三方工具。
- 单条结果的 `feedbackScore` / `feedbackPercentage` 可以粗判卖家体量。
- itemId 在 API 里是 `v1|366033392967|0` 这种格式，脚本会自动转成网页链接和人类可读的 id。

## 硬限制（撞过墙的）

- **Browse 搜索必须有 `q` 或 `category_ids`。** eBay 没有“按卖家列全部商品”的接口，只给 `--seller` 不给关键词会直接报 400。
- `limit` 最大 200，`offset` 最大 10000，翻页由脚本的 `--pages` 处理。
- **价格过滤必须同时带 `priceCurrency`**，否则 eBay 会静默忽略整个价格区间（脚本已自动补 USD，非美元市场用 `--currency`）。
- `cats` 走 Stores API，只返回分类结构的 id / name / order / level，**不返回商品数，也不返回某商品属于哪个店铺分类**。

## token 出问题怎么办

按顺序排：

1. `python3 scripts/ebay.py token` 报错 → appid / certid 有问题。先核对 `~/.ebay-api/ebay.json` 里的 certid 是否和开发者后台一致（尾号容易看错，能用 client_credentials 拿到 token 就证明配对正确）。
2. `python3 scripts/ebay.py whoami` 报“刷新失败” → refresh token 过期或被撤销，走 [references/oauth.md](references/oauth.md) 重授权。
3. 生产环境 keyset 一直 disabled → 十有八九是没做 Marketplace Account Deletion 豁免，见 [references/oauth.md](references/oauth.md)。

## 更多

- **完整授权流程、豁免申请、scope 选择、401 排查** → [references/oauth.md](references/oauth.md)
- **哪些接口活着、哪些已经死了（Trading API 410、老 listing 改不了等），别再重试** → [references/capabilities.md](references/capabilities.md)
