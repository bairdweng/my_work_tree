---
name: ebay-publish
description: 通过 eBay Inventory API 真正把商品发布到 eBay（建仓库地点、建 inventory_item、建 offer、publish），以及发布后改价、改库存、改图、查状态、查额度，和把本地图上传到 eBay 图床（EPS）。触发场景：用户说“发到 eBay / 上架这个 listing / 帮我 publish / 把价格改成 X / 库存改成 5 / 这条为什么发不出去 / 报 25019 / 报 25402 / 额度满了发不了 / 图片显示不出来 / 图全裂了 / 传图床”等。只管 Inventory API 体系内的商品；网页或旧 Trading API 发的历史 listing 改不了。
---

# eBay 发布（Inventory API）

## 一条命令跑通

```bash
export EBAY_API_HOME="/Users/Zhuanz1/Desktop/my_work_tree/secrets/ebay_key"
python3 scripts/publish.py status 404874573011
```

能打印出 offer 状态，说明 token 和网络都正常。`EBAY_API_HOME` **必须 export**，否则 exchange 会写到 `~/.ebay-api/`（沙箱不可写）。

## 依赖

脚本复用 `../ebay-api/scripts/ebay.py` 取 token（自动按 `EBAY_KEY_FILE` → `~/.ebay-api` → 仓库 `secrets/ebay_key/` 顺序找凭证）。

查找顺序：环境变量 `EBAY_PUBLISH_EBAY_SCRIPTS` → `../../../ebay-api/scripts`（同仓库兄弟目录）→ `~/Desktop/my_work_tree/.skills/ebay-api/scripts`。

## spec.json

每个 SKU 目录放一份 `spec.json`，内容从 `listing.md` 抄过来，脚本只认这个文件：

```json
{
  "sku": "rc-tool-bag-eva-26cm",
  "title": "RC Hobby Tool Case Hard Shell Carry Bag with Dividers for 1/30 SCX30 Crawler",
  "descriptionFile": "description.html",
  "images": ["https://i.ebayimg.com/00/s/MTYwMFgxNjAw/z/xxx/$_1.PNG?set_id=8800005007"],
  "aspects": {"Brand": ["Unbranded"], "Type": ["Field Gear/Box"]},
  "categoryId": "68407",
  "condition": "NEW",
  "price": "44.99",
  "quantity": 1,
  "package": {"weightKg": 0.7, "length": 28, "width": 25, "height": 12},
  "locationKey": "gz-warehouse",
  "policies": {
    "fulfillment": "SpeedPAK Worldwide",
    "payment": "Managed Payments",
    "return": "US 30-Day Returns"
  }
}
```

`policies` 可以写 policy **名称**，脚本自动换成 id；也可以直接写 id。名称解析不到会报错并列出可选名称。

## 命令

```bash
# 0. 看账号侧现成资源（三套政策 id、仓库地点、剩余额度线索）
python3 scripts/publish.py policies
python3 scripts/publish.py location list

# 1. 建仓库地点（只需一次，幂等）
python3 scripts/publish.py location add gz-warehouse \
  --name "Guangzhou Warehouse" --city Guangzhou --province Guangdong \
  --postal 510700 --country CN --line1 "Huangpu District"

# 1.5 图片先传 eBay 图床（EPS），拿 i.ebayimg.com 地址
python3 scripts/upload_media.py images/watermarked/*.png

# 2. 建/更新 inventory_item（标题、图片、描述、属性、包裹重量）
python3 scripts/publish.py item <spec.json>

# 3. 建/更新 offer（价格、数量、类目、政策）
python3 scripts/publish.py offer <spec.json>

# 4. 发布
python3 scripts/publish.py publish <spec.json>

# 5. 发布后维护
python3 scripts/publish.py price <offerId> 49.99
python3 scripts/publish.py qty   <offerId> 5
python3 scripts/publish.py images <sku> https://a.jpg https://b.jpg
python3 scripts/publish.py status <offerId>
```

整条链一次跑完：`python3 scripts/publish.py all <spec.json>`（location → item → offer → publish）。

## 硬约束（撞过墙，别再试）

1. **大陆/香港卖家直邮美国，刊登内只能用 SpeedPAK**。政策里只要出现非 SpeedPAK 服务（例如网页上选 Economy Shipping 落库成 `GENERIC/Other`），publish 直接 `25019`。
2. 服务码拼写固定，别"纠正"：
   - 国内段（DOMESTIC）→ `US_StandardSppedPAK`
   - 国际段（INTERNATIONAL）→ `US_IntlStandardSppedPAK`
   - 经济线 → `US_IntlEconomySppedPAK`
3. 政策必须有 DOMESTIC 段，否则 `DOMESTIC_SHIPPING_REQUIRED`；每个 INTERNATIONAL 服务必须自带 `shipToLocations`，否则 `INTERNATIONAL_DESTINATION_CANT_BE_EMPTY`。
4. **图片必须先传 eBay 图床**。用 `scripts/upload_media.py`（Media API，`apim.ebay.com`）把本地图直传 EPS，拿 `i.ebayimg.com` 地址再写进 `imageUrls`。eBay **不会**替你转存外链，用临时短链（如 `aka.doubaocdn.com`）当商品图，链接一过期前台全部裂图——2026-12 已经真实发生过两条 listing。
   ```bash
   python3 scripts/upload_media.py images/watermarked/*.png   # 逐行输出 EPS 地址
   python3 scripts/publish.py images <sku> <url1> <url2> ...  # 写回 inventory_item
   ```
   `item` / `all` / `images` 现在自带闸门：图片不是 `i.ebayimg.com` 就直接拒跑并提示上传，只有加 `--allow-external` 才放行自有长期域名。
5. **已发布 offer 不能再 publish**（`25402`）。改价改量走 `PUT /offer` 实时生效；改标题/图/描述走 `PUT inventory_item`，靠库存侧同步；确实没同步就在 Seller Hub 网页改（改图不占额度）。
6. **刊登额度 = 活跃 + 已售 累计**。改库存不释放，结束一条在售 listing 才立即释放；额度按注册站（香港号是 ebay.com.hk）管理，不是 ebay.com。
7. 提额自助入口常对香港新号不开放，走 `https://cbtreport.ebay.com.hk/` 的额度快速通道，或直接打客服电话。

完整错误码含义见 [references/pitfalls.md](references/pitfalls.md)。

## 不要做的事

- 不要为了"试试看"反复调 publish：publish 会真实校验并可能消耗额度，先用 `item` / `offer` 把数据写对，最后只发一次。
- 不要用 `GENERIC/Other` 塞国内段；不要为了缩短 EDD 把处理时间改成 1 天。
- 不要在没有 `spec.json` 的情况下手拼 JSON 调接口——字段散、易漏，漏一个就多一轮报错。