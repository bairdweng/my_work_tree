#!/usr/bin/env python3
"""抖店开放平台极简客户端：签名 / token / 通用调用。

凭证查找顺序：
1. 环境变量 DOUDIAN_KEY_FILE（目录或 doudian.json 文件）
2. ~/.doudian/doudian.json
3. 仓库 data/doudian_key/doudian.json（当前目录向上找，兜底 ~/Desktop/my_work_tree）

doudian.json 字段：
{
  "app_key": "7xxxxxxxxxxxxxxx",
  "app_secret": "xxxxxxxx",
  "shop_id": "12345678",
  "sign_method": "md5"          // md5 或 hmac-sha256，默认 md5
}

用法：
  python3 doudian.py where
  python3 doudian.py token                 # 取 access_token 并缓存（7 天）
  python3 doudian.py token --refresh       # 用 refresh_token 刷新
  python3 doudian.py call token.create '{}'  # 通用调用，param_json 直接传
"""
import hashlib
import hmac
import json
import os
import sys
import time
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone

API = "https://openapi-fxg.jinritemai.com"
TS_FMT = "%Y-%m-%d %H:%M:%S"
TZ = timezone(timedelta(hours=8))


# ---------------- 凭证 ----------------
def _candidates():
    env = os.environ.get("DOUDIAN_KEY_FILE")
    if env:
        yield env if os.path.isfile(env) else os.path.join(env, "doudian.json")
    yield os.path.expanduser("~/.doudian/doudian.json")
    d = os.getcwd()
    while True:
        yield os.path.join(d, "data", "doudian_key", "doudian.json")
        parent = os.path.dirname(d)
        if parent == d:
            break
        d = parent
    yield os.path.expanduser("~/Desktop/my_work_tree/data/doudian_key/doudian.json")


def cfg():
    for p in _candidates():
        if p and os.path.isfile(p):
            with open(p) as f:
                c = json.load(f)
            c["_path"] = p
            for k in ("app_key", "app_secret", "shop_id"):
                if not c.get(k):
                    sys.exit(f"凭证文件 {p} 缺少字段 {k}")
            return c
    sys.exit("找不到 doudian.json，按 SKILL.md 放到 data/doudian_key/ 下")


def cache_dir():
    return os.environ.get("DOUDIAN_API_HOME") or os.path.expanduser("~/.doudian")


def token_path():
    return os.path.join(cache_dir(), "access_token.json")


# ---------------- 签名 ----------------
def _dumps(param):
    """抖店要求：key 升序、分隔符不带空格、HTML 特殊字符转义。"""
    return json.dumps(param, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def sign(params, secret, method="md5"):
    """params: 除 sign/sign_method 外的全部请求参数（值均为字符串）。"""
    items = sorted((k, str(v)) for k, v in params.items()
                   if k not in ("sign", "sign_method"))
    raw = "".join(k + v for k, v in items)
    payload = secret + raw + secret
    if method == "hmac-sha256":
        return hmac.new(secret.encode(), payload.encode(), hashlib.sha256).hexdigest()
    return hashlib.md5(payload.encode()).hexdigest()


def now_ts():
    return datetime.now(TZ).strftime(TS_FMT)


def call(method, param=None, token=None, c=None, sign_method=None):
    c = c or cfg()
    sm = sign_method or c.get("sign_method") or "md5"
    params = {
        "app_key": c["app_key"],
        "method": method,
        "param_json": _dumps(param or {}),
        "timestamp": now_ts(),
        "v": "2",
    }
    if token:
        params["access_token"] = token
    params["sign_method"] = sm
    params["sign"] = sign(params, c["app_secret"], sm)
    url = API + "/" + method.replace(".", "/") + "?" + urllib.parse.urlencode(params)
    req = urllib.request.Request(url, data=b"", method="POST")
    try:
        with urllib.request.urlopen(req, timeout=40) as r:
            return r.status, json.loads(r.read().decode() or "{}")
    except urllib.error.HTTPError as e:
        body = e.read().decode()[:800]
        try:
            return e.code, json.loads(body)
        except Exception:
            return e.code, body


# ---------------- token ----------------
def get_token(force=False, refresh=False):
    c = cfg()
    tp = token_path()
    if not force and os.path.isfile(tp):
        try:
            d = json.load(open(tp))
            if d.get("app_key") == c["app_key"] and time.time() < d.get("expire_at", 0) - 600:
                return d["access_token"]
        except Exception:
            pass

    if refresh and os.path.isfile(tp):
        old = json.load(open(tp))
        st, r = call("token.refresh", {
            "app_key": c["app_key"],
            "app_secret": c["app_secret"],
            "grant_type": "refresh_token",
            "refresh_token": old.get("refresh_token", ""),
        }, c=c)
    else:
        st, r = call("token.create", {
            "code": "",
            "grant_type": "authorization_self",
            "shop_id": str(c["shop_id"]),
        }, c=c)

    data = r.get("data") if isinstance(r, dict) else None
    if not data or not data.get("access_token"):
        sys.exit(f"取 token 失败：HTTP {st} {json.dumps(r, ensure_ascii=False)[:400]}")
    expire = data.get("expires_in") or data.get("expire_in") or 604800
    os.makedirs(cache_dir(), exist_ok=True)
    with open(tp, "w") as f:
        json.dump({
            "app_key": c["app_key"],
            "shop_id": str(c["shop_id"]),
            "access_token": data["access_token"],
            "refresh_token": data.get("refresh_token", ""),
            "expire_at": time.time() + int(expire),
            "saved_at": now_ts(),
        }, f, indent=2)
    os.chmod(tp, 0o600)
    return data["access_token"]


# ---------------- 命令 ----------------
def cmd_where(argv):
    c = cfg()
    print("凭证:", c["_path"])
    print("app_key:", c["app_key"][:6] + "..." + c["app_key"][-4:])
    print("shop_id:", c["shop_id"])
    print("sign_method:", c.get("sign_method", "md5"))
    print("token 缓存:", token_path(), "(存在)" if os.path.isfile(token_path()) else "(无)")


def cmd_token(argv):
    force = "--force" in argv
    refresh = "--refresh" in argv
    t = get_token(force=force or refresh, refresh=refresh)
    print("access_token 可用:", t[:8] + "..." + t[-6:])


def cmd_call(argv):
    if len(argv) < 1:
        sys.exit('用法: doudian.py call <method> \'{"k":"v"}\' [--no-token]')
    method = argv[0]
    param = json.loads(argv[1]) if len(argv) > 1 and argv[1].startswith("{") else {}
    token = None if "--no-token" in argv else get_token()
    st, r = call(method, param, token=token)
    print("HTTP", st)
    print(json.dumps(r, ensure_ascii=False, indent=2))


def main():
    if len(sys.argv) < 2:
        print(__doc__)
        return
    cmd, argv = sys.argv[1], sys.argv[2:]
    {"where": cmd_where, "token": cmd_token, "call": cmd_call}.get(cmd, lambda a: print(__doc__))(argv)


if __name__ == "__main__":
    main()
