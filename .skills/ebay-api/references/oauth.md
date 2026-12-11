# eBay OAuth 授权完全指南

目录：1 资产与字段 → 2 应用级 token → 3 用户级 token → 4 生产 keyset 开号顺序 → 5 scope → 6 报错对照 → 7 安全纪律

---

## 1. 资产与字段

凭证统一放在仓库 `my_work_tree/data/ebay_key/`（`data/` 被 `.gitignore` 排除，远端只有加密包 `data.enc.tar.gz`）：

- `ebay.json`：生产凭证平铺在顶层（`devid` / `appid` / `certid` / `runame` / `siteid`），沙盒凭证放在 `sandbox` 子对象里，不要混用。
- `oauth.json`：用户级 `access_token` / `refresh_token` 备份。过期后脚本会就近刷新并写回同一路径。
- 本机缓存 `~/.ebay-api/`（`ebay.json`、`app_token.json`、`oauth.json`）是可选的，删掉也能跑，脚本会回落到仓库那份。

脚本解析顺序：`EBAY_KEY_FILE` → `~/.ebay-api/ebay.json` → `data/ebay_key/ebay.json`（从 cwd 向上找，兜底 `~/Desktop/my_work_tree`）。`python3 scripts/ebay.py where` 可以确认当前用的是哪份。

字段含义：

| 字段 | 是什么 | 从哪拿 |
|---|---|---|
| `devid` | Dev ID（开发者账号标识，调 Trading API 的老体系才用） | Developer Program 首页 |
| `appid` | App ID / Client ID，`<品牌名>-<应用名>-PRD-<随机串>` 这种 | Application Keys 页 |
| `certid` | Cert ID / Client Secret，`PRD-...` 开头 | 同一页，点 Show 才可见 |
| `runame` | RuName，不是 URL，是 eBay 给你的一串回跳标识 | User tokens → Get a Token from eBay 里配置后生成 |
| `siteid` | 站点号，美国 `0` | 固定值 |

token 文件：

| 文件 | 内容 | 有效期 |
|---|---|---|
| `~/.ebay-api/app_token.json` | 应用级 access_token | 约 2 小时，脚本自动续 |
| `~/.ebay-api/oauth.json` | 用户级 access_token + refresh_token | access 2 小时，refresh 约 18 个月 |

⚠️ 生产（PRD）和沙盒（SBX）是两套完全独立的 ID，混用只会得到 `invalid_client`。生产 App ID 里带 `-PRD-`，沙盒带 `-SBX-`。

---

## 2. 应用级 token（不需要用户登录）

只查公开商品数据时用这个，最省事。

```bash
curl -s -X POST https://api.ebay.com/identity/v1/oauth2/token \
  -H "Content-Type: application/x-www-form-urlencoded" \
  -u "<appid>:<certid>" \
  -d "grant_type=client_credentials&scope=https://api.ebay.com/oauth/api_scope"
```

返回里的 `access_token` 就是 Bearer。调用时加 header：

```
Authorization: Bearer <access_token>
X-EBAY-C-MARKETPLACE-ID: EBAY_US
```

脚本封装：`python3 scripts/ebay.py token`。

**适用范围**：Browse API（搜商品、单品详情）。**不适用**：任何卖家侧接口（Stores / Inventory / Fulfillment 都要求用户级 token）。

---

## 3. 用户级 token（authorization code 流程）

只有要动自己店铺的数据（读店铺分类、读写 inventory）时才需要。

### 3.1 先在后台登记 RuName

Developer Portal → 你的 application → **User tokens** → *Get a Token from eBay via Your Application* → Add eBay Redirect URL：

- **Your auth accepted URL**：用户同意后浏览器跳回的地址。没有服务器就填一个你能看到参数的页面（甚至可以先填 `https://www.ebay.com/` 之外的任意你可控页），关键是能从地址栏/回跳 URL 里读到 `code=`。
- **Your privacy policy URL**：必填，随便一个能打开的隐私页。
- 保存后得到的 **RuName** 形如 `<账号名>-<应用名>-<随机串>`，填进 `ebay.json`。

### 3.2 拼授权链接

```
https://auth.ebay.com/oauth2/authorize
  ?client_id=<appid>
  &response_type=code
  &redirect_uri=<RuName>          ← 注意：这里填 RuName，不是 URL
  &scope=<空格分隔的 scope>
```

脚本：`python3 scripts/ebay.py url`，直接打印整条链接。

用户登录 eBay 账号 → 点 Agree → 浏览器跳到 `accept URL?code=v^1.1%23i^1%23...`。

### 3.3 用 code 换 token

```bash
curl -s -X POST https://api.ebay.com/identity/v1/oauth2/token \
  -H "Content-Type: application/x-www-form-urlencoded" \
  -u "<appid>:<certid>" \
  -d "grant_type=authorization_code" \
  -d "code=<上一步的 code>" \
  -d "redirect_uri=<runame>"
```

脚本：`python3 scripts/ebay.py exchange "<code>"`，会把 `access_token` / `refresh_token` 写进 `oauth.json`。

**code 一次性且只有几分钟寿命**，超时或重复使用都会 `invalid_grant`，只能重走 3.2。

### 3.4 续期

```bash
curl -s -X POST https://api.ebay.com/identity/v1/oauth2/token \
  -u "<appid>:<certid>" \
  -d "grant_type=refresh_token" \
  -d "refresh_token=<refresh>" \
  -d "scope=<和授权时一致的 scope>"
```

脚本 `whoami` / `cats` 都会自动调这一步。**scope 必须与首次授权时一致**，否则报 `invalid_scope`。

---

## 4. 生产 keyset 的开号顺序（最容易卡在这）

1. 注册 eBay Developer Program，创建 application，拿到 App ID / Cert ID。
2. **先去配 Marketplace Account Deletion（市场账号删除）通知**，否则生产 keyset 永远是 disabled 状态，取 token 报 403。
   - 选择 **Exempted from Marketplace Account Deletion / 豁免**。
   - reason 选 **`I do not persist eBay data`**（不落库、不持久化 eBay 数据）。
   - 提交后等审核，状态变成 *Exemption has been granted* 才算过。
3. 这时 keyset 才会从 disabled 变成 enabled，client_credentials 才能出 token。
4. 需要卖家侧接口，再按第 3 节做一次用户授权。

先做 2 再做别的，顺序反了会白等。

---

## 5. 常用 scope

| scope | 能干什么 |
|---|---|
| `https://api.ebay.com/oauth/api_scope` | 应用级基础，Browse 搜索 |
| `.../oauth/api_scope/sell.stores` | Stores API：店铺分类 |
| `.../oauth/api_scope/sell.inventory` | Inventory API：库存、offer、发布 |
| `.../oauth/api_scope/sell.account` | 账号政策、退货、付款配置 |
| `.../oauth/api_scope/sell.fulfillment` | 订单、发货 |

scope 是**授权时一次性定下**的，事后想加新 scope 必须重新走一遍 authorization code（refresh token 不会自动扩权）。

---

## 6. 报错对照

| 现象 | 原因 | 处理 |
|---|---|---|
| `invalid_client` | appid / certid 错、生产沙盒混用、base64 拼错 | 用 client_credentials 试，能出 token 就说明这对 ID 没问题 |
| `invalid_grant` | code 过期/已用过；refresh token 过期或被用户撤销 | 重走 3.2 |
| `invalid_scope` | refresh 时 scope 和授权时不一致 | 用首次授权的 scope 原样传 |
| `unauthorized_client` / keyset disabled | 没做 Marketplace Account Deletion 豁免 | 见第 4 节 |
| 401 + `Invalid access token` | access token 过期（2 小时） | 重新取，脚本自动处理 |
| 403 `Insufficient permissions` | 拿应用级 token 调卖家侧接口 | 换用户级 token |
| Trading API 一律 410 | 老 SOAP 接口已下线 | 见 [capabilities.md](capabilities.md)，别再试 |

---

## 7. 安全纪律

- `ebay.json` / `oauth.json` / `app_token.json` 一律 `chmod 600`，不进 git，不贴进聊天窗口，不截图。
- refresh token 等于店铺的操作权限，泄露就换一套 keyset 并撤销授权。
- 生成脚本时不要把 Cert ID 写死在代码里，统一从 `~/.ebay-api/ebay.json` 读。
