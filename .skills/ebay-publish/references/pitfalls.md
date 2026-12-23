# 报错对照与踩坑记录

## Inventory API 链路

```
PUT /sell/inventory/v1/location/{merchantLocationKey}
PUT /sell/inventory/v1/inventory_item/{sku}
POST|PUT /sell/inventory/v1/offer
POST /sell/inventory/v1/offer/{offerId}/publish
```

顺序不能颠倒：offer 引用 sku 和政策 id，publish 引用 offer。

## 错误码

| 码 | 真实含义 | 解决 |
|---|---|---|
| `25019` | 政策里出现非 SpeedPAK 的运送服务 | 运送政策只留 `US_StandardSppedPAK` / `US_IntlStandardSppedPAK`（经济线 `US_IntlEconomySppedPAK`），carrier 一律 `GENERIC` |
| `25002` | 一种：额度已满；另一种：字段缺失（尤其 aspects / 包裹重量） | 先看有多少条错误节点；额度类会明确写 `reached N items this month` |
| `25402` | offer 已发布，不能再 publish | 改 offer 走 `PUT /offer`；改图/标题/描述走 `PUT inventory_item`；仍不同步去网页改 |
| `20403` | 政策 id 不属于当前账号 / marketplace | 确认 `marketplace_id=EBAY_US` 且 policyId 是当前账号的 |
| `216022 DOMESTIC_SHIPPING_REQUIRED` | 政策只有国际段 | 政策里必须加一条 domestic 服务 |
| `216171 INTERNATIONAL_SHIPPING_LOCALITY_REQUIRED` | 国际服务没写 `shipToLocations` | 每个 INTERNATIONAL service 都要带目的地列表 |
| `401` | token 过期 | `export EBAY_API_HOME="/Users/Zhuanz1/Desktop/my_work_tree/secrets/ebay_key"` 后重跑，脚本只用 refresh 换 access |

## Trading API 已死

`/ws/api.dll`、`/wsapi?callname=` 全部返回 **410 Gone**（空 body）。`AddFixedPriceItem`、`ReviseFixedPriceItem`、`UploadSiteHostedPictures` 都别试了。

推论：
- 老 listing（网网页或第三方工具发的）**没有 inventory_item 对应的 sku，改不了**，只能网页操作。

## 图片必须进 eBay 图床（2026-12 踩坑）

**错误认知**：以为 `imageUrls` 只吃公网 URL、eBay 会自动转存到 `i.ebayimg.com`。
**实际**：eBay **不转存**。你填什么 URL，前台就加载什么 URL。2026-12 有两条 listing 用了豆包 CDN 的临时短链（`aka.doubaocdn.com/s/xxxx`），链接过期后返回 `url is expired`，前台 8 张图全裂。

**正确做法**：用官方 Media API 直传 EPS，拿 `i.ebayimg.com` 永久地址：

```bash
cd ~/Desktop/my_work_tree/.skills/ebay-publish
export EBAY_API_HOME="/Users/Zhuanz1/Desktop/my_work_tree/secrets/ebay_key"

# 1. 本地图直传 EPS，逐行输出 i.ebayimg.com 地址
python3 scripts/upload_media.py images/watermarked/*.png

# 2. 把地址更新到 inventory_item（已发布 listing 由库存侧同步）
python3 scripts/publish.py images <sku> <url1> <url2> ...
```

接口：`POST https://apim.ebay.com/commerce/media/v1_beta/image/create_image_from_file`（multipart，字段名 `image`，scope 走 `sell.inventory`，返回 201 + `imageUrl`）。注意域名是 **apim.ebay.com**，不是 api.ebay.com。

**禁用清单**：
- 临时图床短链（`aka.doubaocdn.com`、任何带有效期/签名的 CDN 链接）
- 只有当文件已经在 `i.ebayimg.com` 或你自己控制的长期稳定域名时，才可以直接写进 `imageUrls`
- EPS 图上传后 30 天内没挂到 listing 上会被回收，传完立刻挂

## 服务码拼写

官方文档里就是 **SppedPAK**（错拼），照抄，别改成 SpeedPAK：

- `US_StandardSppedPAK` — 标准线，5–12 天，美国段最常用
- `US_IntlStandardSppedPAK` — 国际段标准
- `US_IntlEconomySppedPAK` — 经济线

## 额度口径

- 额度 = **活跃 listing 件数 + 已售件数** 的月度累计，按注册站统计（香港号在 ebay.com.hk）。
- 改库存 / 改价 **不释放**；结束（end）一条在售 listing **立即释放**。
- 无限期（GTC）listing 计入额度，达上限不会自动续期。
- 自助提额入口常对新号关闭（会提示"你在其它 eBay 站点注册"）：走 `https://cbtreport.ebay.com.hk/` 快速通道，或打客服电话（提前备好：公司名、主营类目、月销预估、货源凭证）。

## 市场与合规

- 大陆卖家直邮美国的刊登只允许 SpeedPAK，这条是政策硬约束，不是 API bug。
- 主图不要带第三方品牌 logo。Brand 写 `Unbranded` 的 listing 出现品牌印花属于图文不符，会被下架。
- 类目属性只有该品类支持的字段才收；RC Tools & Sets 不收 Color / Material / 尺寸，硬塞会 25002。