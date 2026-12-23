#!/usr/bin/env python3
"""eBay Inventory API 发布工具。

子命令:
  status <offerId>            查看 offer 状态
  policies                    列出三套业务政策（含 id）
  location list               列出仓库地点
  location add <key> ...      建仓库地点
  item <spec.json>            建/更新 inventory_item
  offer <spec.json>           建/更新 offer（自动解析政策名→id）
  publish <spec.json>         publish
  all <spec.json>             item → offer → publish
  price <offerId> <usd>       改价（立即生效）
  qty <offerId> <n>           改数量（立即生效）
  images <sku> <url> ...      改图（走 inventory_item 同步）

用法前提: export EBAY_API_HOME="/Users/Zhuanz1/Desktop/my_work_tree/secrets/ebay_key"
图片必须先是 i.ebayimg.com（用 upload_media.py 传），否则 item/all/images 会拒跑。
"""
import argparse
import json
import os
import sys
import urllib.error
import urllib.request
from pathlib import Path
from urllib.parse import urlparse

BASE = "https://api.ebay.com"
DEFAULT_LOCATION = "gz-warehouse"


def _load_ebay_module():
    """定位并导入 ebay-api 技能的 ebay.py（只用它取 token）。"""
    cands = []
    env = os.environ.get("EBAY_PUBLISH_EBAY_SCRIPTS")
    if env:
        cands.append(Path(env))
    here = Path(__file__).resolve()
    cands.append(here.parents[2] / "ebay-api" / "scripts")          # .skills/ebay-api/scripts
    cands.append(Path.home() / "Desktop/my_work_tree/.skills/ebay-api/scripts")
    cands.append(Path.home() / ".doubao/agent_mode/workspace/.skills/ebay-api/scripts")
    for c in cands:
        if (c / "ebay.py").exists():
            sys.path.insert(0, str(c))
            import importlib
            return importlib.import_module("ebay")
    raise SystemExit(
        "找不到 ebay.py。请设置 EBAY_PUBLISH_EBAY_SCRIPTS 指向 ebay-api/scripts 目录。")


ebay = _load_ebay_module()


def token():
    return ebay.user_token()


def api(method, path, payload=None):
    data = json.dumps(payload).encode() if payload is not None else None
    req = urllib.request.Request(BASE + path, data=data, method=method)
    req.add_header("Authorization", "Bearer " + token())
    req.add_header("Content-Type", "application/json")
    req.add_header("Accept", "application/json")
    req.add_header("Content-Language", "en-US")
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            body = r.read().decode()
            return r.status, (json.loads(body) if body.strip() else {})
    except urllib.error.HTTPError as e:
        body = e.read().decode()
        try:
            return e.code, json.loads(body)
        except Exception:
            return e.code, {"raw": body[:800]}


def fail(step, status, body):
    print(f"[{step}] HTTP {status}")
    print(json.dumps(body, ensure_ascii=False, indent=1)[:1200])
    sys.exit(1)


# ---------- spec ----------

def load_spec(path):
    p = Path(path)
    spec = json.loads(p.read_text(encoding="utf-8"))
    base = p.parent

    desc = spec.get("listingDescription") or spec.get("descriptionFile")
    if desc is None:
        spec["_description"] = ""
    elif desc.lstrip().startswith("<"):
        spec["_description"] = desc
    else:
        spec["_description"] = (base / desc).read_text(encoding="utf-8")
    return spec


def resolve_policy_id(kind, value):
    if value and value.isdigit():
        return value
    path = f"/sell/account/v1/{kind}_policy?marketplace_id=EBAY_US"
    st, body = api("GET", path)
    if st != 200:
        fail(f"读取 {kind} 政策", st, body)
    items = body.get(f"{kind}Policies", [])
    for it in items:
        if it.get("name") == value:
            return it.get(f"{kind}PolicyId")
    names = [it.get("name") for it in items]
    raise SystemExit(f"找不到 {kind} 政策「{value}」。现有：{names}")


def policy_ids(spec):
    pol = spec.get("policies") or {}
    return {
        "fulfillmentPolicyId": resolve_policy_id("fulfillment", pol.get("fulfillment", "")),
        "paymentPolicyId": resolve_policy_id("payment", pol.get("payment", "")),
        "returnPolicyId": resolve_policy_id("return", pol.get("return", "")),
    }


def check_image_urls(urls, allow_external=False):
    """拦掉会过期/不可控的外链图床。eBay 不转存外链，短链过期前台就裂图。"""
    ok_hosts = ("i.ebayimg.com",)
    bad_hosts = ("doubaocdn.com", "catbox.moe", "0x0.st", "tmpfiles.org",
                 "transfer.sh", "file.io", "ibb.co", "postimg.cc", "imgur.com",
                 "oss-process", "x-expires", "signature=")
    bad = []
    for u in urls:
        host = urlparse(u).netloc.lower()
        if any(h in u.lower() for h in bad_hosts):
            bad.append(u)
        elif not host.endswith(ok_hosts) and not allow_external:
            bad.append(u)
    if bad and not allow_external:
        msg = ["这些图片地址不是 eBay 图床地址，eBay 不会替你转存，链接一失效前台就会裂图："]
        msg += [f"  - {u}" for u in bad]
        msg += ["", "正确做法：python3 scripts/upload_media.py <本地图...> 拿到 i.ebayimg.com 地址再写。",
                "确有必要用自有长期域名时，加 --allow-external 显式放行。"]
        raise SystemExit("\n".join(msg))


def inventory_item_body(spec, allow_external=False):
    check_image_urls(spec["images"], allow_external)
    pkg = spec.get("package") or {}
    body = {
        "product": {
            "title": spec["title"],
            "description": spec["_description"],
            "imageUrls": spec["images"],
            "aspects": spec.get("aspects", {}),
        },
        "condition": spec.get("condition", "NEW"),
        "availability": {"shipToLocationAvailability": {"quantity": spec.get("quantity", 1)}},
    }
    if pkg:
        body["packageWeightAndDimensions"] = {
            "weight": {"value": pkg.get("weightKg", 0.7), "unit": "KILOGRAM"},
            "dimensions": {
                "length": pkg.get("length", 28),
                "width": pkg.get("width", 25),
                "height": pkg.get("height", 12),
                "unit": "CENTIMETER",
            },
        }
    return body


def offer_body(spec, policies):
    return {
        "sku": spec["sku"],
        "marketplaceId": "EBAY_US",
        "format": "FIXED_PRICE",
        "availableQuantity": spec.get("quantity", 1),
        "categoryId": str(spec["categoryId"]),
        "listingDescription": spec["_description"],
        "listingDuration": spec.get("listingDuration", "GTC"),
        "merchantLocationKey": spec.get("locationKey", DEFAULT_LOCATION),
        "pricingSummary": {"price": {"currency": "USD", "value": str(spec["price"])}},
        "listingPolicies": policies,
    }


def find_offer(sku):
    st, body = api("GET", f"/sell/inventory/v1/offer?sku={urllib.request.quote(sku)}")
    if st == 200 and body.get("offers"):
        return body["offers"][0].get("offerId")
    return None


# ---------- commands ----------

def cmd_status(a):
    st, body = api("GET", f"/sell/inventory/v1/offer/{a.offerId}")
    if st != 200:
        fail("status", st, body)
    for k in ("offerId", "status", "availableQuantity", "pricingSummary", "merchantLocationKey"):
        print(f"{k} = {json.dumps(body.get(k), ensure_ascii=False)}")
    print("listing =", json.dumps(body.get("listing"), ensure_ascii=False))


def cmd_policies(a):
    for kind in ("fulfillment", "payment", "return"):
        st, body = api("GET", f"/sell/account/v1/{kind}_policy?marketplace_id=EBAY_US")
        if st != 200:
            print(f"{kind}: HTTP {st} {str(body)[:160]}")
            continue
        print(f"[{kind}]")
        for it in body.get(f"{kind}Policies", []):
            print("  ", it.get(f"{kind}PolicyId"), "|", it.get("name"))


def cmd_location(a):
    if a.action == "list":
        st, body = api("GET", "/sell/inventory/v1/location?limit=50")
        if st != 200:
            fail("location list", st, body)
        for loc in body.get("locations", []):
            print(loc.get("merchantLocationKey"), "|", loc.get("name"),
                  "|", json.dumps(loc.get("location", {}).get("address", {}), ensure_ascii=False))
        if not body.get("locations"):
            print("（空）")
        return

    payload = {
        "location": {"address": {
            "addressLine1": a.line1,
            "city": a.city,
            "stateOrProvince": a.province,
            "postalCode": a.postal,
            "country": a.country,
        }},
        "name": a.name,
        "merchantLocationStatus": "ENABLED",
        "locationTypes": ["WAREHOUSE"],
        "merchantLocationType": "WAREHOUSE",
    }
    st, body = api("POST", f"/sell/inventory/v1/location/{a.key}", payload)
    print(f"location {a.key}: HTTP {st}", "" if st < 300 else json.dumps(body, ensure_ascii=False)[:400])
    if st >= 300:
        sys.exit(1)


def cmd_item(a):
    spec = load_spec(a.spec)
    st, body = api("PUT", f"/sell/inventory/v1/inventory_item/{spec['sku']}",
                   inventory_item_body(spec, getattr(a, "allow_external", False)))
    print(f"inventory_item {spec['sku']}: HTTP {st}", "" if st < 300 else json.dumps(body, ensure_ascii=False)[:500])
    if st >= 300:
        sys.exit(1)


def cmd_offer(a):
    spec = load_spec(a.spec)
    policies = policy_ids(spec)
    print("policies:", json.dumps(policies, ensure_ascii=False))
    body = offer_body(spec, policies)
    existing = spec.get("offerId") or find_offer(spec["sku"])
    if existing:
        st, resp = api("PUT", f"/sell/inventory/v1/offer/{existing}", body)
        print(f"offer {existing} 更新: HTTP {st}")
    else:
        st, resp = api("POST", "/sell/inventory/v1/offer", body)
        print(f"offer 新建: HTTP {st}")
        if st < 300:
            print("offerId =", resp.get("offerId"))
            Path(a.spec).parent.joinpath("offer.json").write_text(
                json.dumps({"offerId": resp.get("offerId")}, indent=1), encoding="utf-8")
    if st >= 300:
        fail("offer", st, resp)


def cmd_publish(a):
    spec = load_spec(a.spec)
    offer_id = spec.get("offerId")
    if not offer_id:
        offer_file = Path(a.spec).parent / "offer.json"
        if offer_file.exists():
            offer_id = json.loads(offer_file.read_text()).get("offerId")
    offer_id = offer_id or find_offer(spec["sku"])
    if not offer_id:
        raise SystemExit("找不到 offerId，先跑 offer 子命令")
    st, body = api("POST", f"/sell/inventory/v1/offer/{offer_id}/publish")
    print(f"publish offer {offer_id}: HTTP {st}")
    print(json.dumps(body, ensure_ascii=False)[:800])
    if st >= 300:
        sys.exit(1)
    if body.get("listingId"):
        print(f"listing: https://www.ebay.com/itm/{body['listingId']}")


def cmd_all(a):
    cmd_item(a)
    cmd_offer(a)
    cmd_publish(a)


def cmd_price(a):
    st, body = api("PUT", f"/sell/inventory/v1/offer/{a.offerId}",
                   {"pricingSummary": {"price": {"currency": "USD", "value": str(a.price)}}})
    print(f"price → ${a.price}: HTTP {st}", "" if st < 300 else json.dumps(body, ensure_ascii=False)[:400])


def cmd_qty(a):
    st, body = api("PUT", f"/sell/inventory/v1/offer/{a.offerId}", {"availableQuantity": a.qty})
    print(f"qty → {a.qty}: HTTP {st}", "" if st < 300 else json.dumps(body, ensure_ascii=False)[:400])


def cmd_images(a):
    check_image_urls(a.urls, getattr(a, "allow_external", False))
    st, body = api("GET", f"/sell/inventory/v1/inventory_item/{a.sku}")
    if st != 200:
        fail("读 inventory_item", st, body)
    body["product"]["imageUrls"] = a.urls
    st, resp = api("PUT", f"/sell/inventory/v1/inventory_item/{a.sku}", body)
    print(f"images → {len(a.urls)} 张: HTTP {st}", "" if st < 300 else json.dumps(resp, ensure_ascii=False)[:400])
    print("已发布 listing 的图由库存侧同步；若前台未刷新，去 Seller Hub 编辑该 listing 手改（不占额度）")


def main():
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)

    p = sub.add_parser("status"); p.add_argument("offerId"); p.set_defaults(func=cmd_status)
    p = sub.add_parser("policies"); p.set_defaults(func=cmd_policies)

    p = sub.add_parser("location")
    p.add_argument("action", choices=["list", "add"])
    p.add_argument("key", nargs="?")
    p.add_argument("--name", default="Guangzhou Warehouse")
    p.add_argument("--line1", default="Huangpu District")
    p.add_argument("--city", default="Guangzhou")
    p.add_argument("--province", default="Guangdong")
    p.add_argument("--postal", default="510700")
    p.add_argument("--country", default="CN")
    p.set_defaults(func=cmd_location)

    for name, fn in (("item", cmd_item), ("offer", cmd_offer),
                     ("publish", cmd_publish), ("all", cmd_all)):
        p = sub.add_parser(name); p.add_argument("spec")
        p.add_argument("--allow-external", action="store_true",
                       help="放行非 eBay 图床的图片地址（默认拦截，防裂图）")
        p.set_defaults(func=fn)

    p = sub.add_parser("price"); p.add_argument("offerId"); p.add_argument("price"); p.set_defaults(func=cmd_price)
    p = sub.add_parser("qty"); p.add_argument("offerId"); p.add_argument("qty", type=int); p.set_defaults(func=cmd_qty)
    p = sub.add_parser("images"); p.add_argument("sku"); p.add_argument("urls", nargs="+")
    p.add_argument("--allow-external", action="store_true",
                   help="放行非 eBay 图床的图片地址（默认拦截，防裂图）")
    p.set_defaults(func=cmd_images)

    a = ap.parse_args()
    if a.cmd == "location" and a.action == "add" and not a.key:
        raise SystemExit("location add 需要 key，例如 gz-warehouse")
    a.func(a)


if __name__ == "__main__":
    main()