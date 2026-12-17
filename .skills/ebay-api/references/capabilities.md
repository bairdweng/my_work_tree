# eBay 接口能力矩阵（实测结论）

结论来自 2026-12 在本机对生产环境 `yourrcstore` 的实测。**标“死”的路径已经撞过墙，不要重试。**

## 活着

| 接口 | 路径 | 认证 | 能干什么 |
|---|---|---|---|
| Browse 搜索 | `GET /buy/browse/v1/item_summary/search` | 应用级 | 按关键词/类目搜在售商品，支持价格区间、卖家、成色过滤，`limit≤200`、`offset≤10000` |
| Browse 单品 | `GET /buy/browse/v1/item/{itemId}` | 应用级 | 单条商品完整信息：标题、价格、运费、退货、类目路径、`localizedAspects`、卖家 feedback |
| Stores 分类 | `GET /sell/stores/v1/store/categories` | 用户级 | 店铺分类的 id / name / order / level |
| Stores 店铺 | `GET /sell/stores/v1/store` | 用户级 | 店铺名、店铺 URL |
| Stores 建分类 | `POST /sell/stores/v1/store/categories` | 用户级 | `{"categoryName": "..."}` |

## 死的（别再试）

| 路径 | 结果 | 说明 |
|---|---|---|
| `POST https://api.ebay.com/ws/api.dll` | **410 Gone**（空 body） | Trading API 全接口下线。带 Authorization、IAF token、改 HTTP/1.1 都没用；`/wsapi` 500，`/ws` 404 |
| Trading API 的 `GetMyeBaySelling` / `ReviseItem` / `SetStoreCategories` | 同上 410 | 老 listing 的批量修改走不了这条路 |
| `GET /sell/inventory/v1/inventory_item` | `{"total": 0}` | 只返回通过 Inventory API 新建的 item；历史刊登不在这里 |
| `GET /sell/inventory/v1/inventory_item/{sku}`（历史 SKU） | 404 | 同上 |
| `GET /sell/listing/v1/...` | 404 | 该接口不存在 |
| 任何“读商品所属店铺分类”的字段 | 不存在 | Browse 返回里只有 `leafCategoryIds`（eBay 系统类目），没有店铺分类 |

## 由此推出的硬结论

1. **eBay 没有“读店铺分类归属”的 API。** 想知道某条 listing 挂在哪个人工分类下，只能看网页。
2. **eBay 没有“改历史 listing 价格/标题/分类”的 REST 接口。** 批量改动只能走 Seller Hub 的报表上传。
3. **批量改店铺分类的唯一可行路径**：下载 `eBay-edit-price-quantity-template`（12 列 + 两行 `#INFO`/`Version` 预置行，不可删），保留原列不动、**在末尾追加一列 `StoreCategory` 填数字分类 ID**，上传后状态变“已完成”即生效。这是验证过能成功写入的方式。
4. **销量数据拿不到。** 需要 Marketplace Insights API（`/buy/marketplace_insights/v1_beta/item_sales/search`），要单独申请合作资格，普通 keyset 无权限。

## 抓取纪律

- 店铺页 `curl` 返回 403；headless 浏览器会跳「请验证您的身份」安全页。**不要用自动化硬抓店铺页**。
- 连续抓同行店铺会触发机器人验证，节奏放到最慢，优先用 Browse API 代替。
- 调试浏览器的 profile 里可能登录的是别的账号，做本店操作前先确认登录身份。
