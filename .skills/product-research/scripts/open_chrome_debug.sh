#!/usr/bin/env bash
# [!] 浏览器口径：默认采集一律用豆包内置浏览器(bib)，禁止启动本地 Chrome/任何外部浏览器；本脚本走本地 Chrome 调试实例，仅当用户当次明确要求用本地 Chrome/调试实例/脚本时才可运行。
# 用你的 Chrome 登录态，另起一个带调试端口的实例，供 CDP 接管。
# 不关你现在的 Chrome，不登录任何新账号，原 profile 只读不改。
#
# 用法：
#   bash open_chrome_debug.sh              # 交互选择资料
#   bash open_chrome_debug.sh "Profile 1"  # 直接指定
#   bash open_chrome_debug.sh --list       # 只列出有哪些资料
#   bash open_chrome_debug.sh --stop       # 关掉调试实例

set -uo pipefail

SRC="$HOME/Library/Application Support/Google/Chrome"
DEST="$HOME/.chrome-debug-profile"
PORT="${PORT:-9222}"
CHROME="/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"

say() { printf '%s\n' "$*"; }

if [[ ! -d "$SRC" ]]; then
  say "[错误] 找不到 Chrome 配置目录：$SRC"
  exit 1
fi

# ---------- 关闭旧实例（复用与 --stop 共用）----------
stop_old() {
  if pgrep -f "user-data-dir=${DEST}" >/dev/null 2>&1; then
    say "关闭旧的调试实例..."
    pkill -f "user-data-dir=${DEST}" 2>/dev/null
    for _ in $(seq 1 20); do
      pgrep -f "user-data-dir=${DEST}" >/dev/null 2>&1 || break
      sleep 0.25
    done
    if pgrep -f "user-data-dir=${DEST}" >/dev/null 2>&1; then
      pkill -9 -f "user-data-dir=${DEST}" 2>/dev/null
      sleep 0.5
    fi
  fi
  # 清掉单例锁，否则新实例会认为 profile 正在被占用
  rm -f "$DEST/SingletonLock" "$DEST/SingletonSocket" "$DEST/SingletonCookie" 2>/dev/null
  return 0
}

if [[ "${1:-}" == "--stop" ]]; then
  stop_old
  if pgrep -f "user-data-dir=${DEST}" >/dev/null 2>&1; then
    say "关闭失败，仍有进程占着 profile"
    exit 1
  fi
  say "已关闭调试实例"
  exit 0
fi

# ---------- 权限预检 ----------
if ! head -c 1 "$SRC/Local State" >/dev/null 2>&1; then
  say "[错误] 读不到 Chrome 数据，macOS 权限不够。"
  say ""
  say "解决：系统设置 → 隐私与安全性 → 完全磁盘访问权限"
  say "      把「终端」（或 iTerm）加进去并打开开关，然后完全退出终端重开。"
  exit 1
fi

# ---------- 列出资料 ----------
profiles=()
for d in "$SRC"/Default "$SRC"/Profile\ *; do
  [[ -d "$d" ]] && profiles+=("$(basename "$d")")
done

if [[ ${#profiles[@]} -eq 0 ]]; then
  say "[错误] 没有找到任何 Chrome 资料目录"
  exit 1
fi

say "检测到 ${#profiles[@]} 个 Chrome 资料："
i=1
for p in "${profiles[@]}"; do
  label=""
  if [[ -f "$SRC/$p/Preferences" ]]; then
    label=$(python3 - "$SRC/$p/Preferences" <<'PY' 2>/dev/null
import json,sys
try:
    d=json.load(open(sys.argv[1]))
    print(d.get("profile",{}).get("name",""))
except Exception:
    print("")
PY
)
  fi
  reddit=""
  for c in "$SRC/$p/Network/Cookies" "$SRC/$p/Cookies"; do
    if [[ -f "$c" ]]; then
      sz=$(du -h "$c" 2>/dev/null | cut -f1)
      cnt=$(grep -ac "reddit" "$c" 2>/dev/null || true)
      reddit="${reddit}· $(basename "$(dirname "$c")")/$(basename "$c") ${sz} reddit命中${cnt:-0}"
      break
    fi
  done
  [[ -z "$reddit" ]] && reddit="· 无 cookie 文件"
  say "  ${i}) ${p}  ${label:+「${label}」 }${reddit}"
  i=$((i+1))
done

if [[ "${1:-}" == "--list" ]]; then
  exit 0
fi

# ---------- 选资料 ----------
ARG="${1:-}"
if [[ -z "$ARG" ]]; then
  printf '选哪个资料（输入序号，回车=1）：'
  read -r ARG
  ARG="${ARG:-1}"
fi

# 传数字按序号解析，传名字按名字
if [[ "$ARG" =~ ^[0-9]+$ ]]; then
  idx=$((ARG-1))
  if (( idx < 0 || idx >= ${#profiles[@]} )); then
    say "[错误] 序号 ${ARG} 超出范围，只有 ${#profiles[@]} 个资料"
    exit 1
  fi
  PROFILE="${profiles[$idx]}"
else
  PROFILE="$ARG"
fi

if [[ ! -d "$SRC/$PROFILE" ]]; then
  say "[错误] 资料不存在：${PROFILE}"
  exit 1
fi

say ""
say "使用资料：${PROFILE}"
say "拷贝到：${DEST}"

# ---------- 已有登录态就跳过拷贝 ----------
REUSE=0
for c in "$DEST/${PROFILE}/Network/Cookies" "$DEST/${PROFILE}/Cookies"; do
  if [[ -s "$c" ]]; then REUSE=1; break; fi
done

if [[ "${1:-}" == "--reset" || "${RESET:-0}" == "1" ]]; then
  REUSE=0
  say "（--reset：强制重新拷贝）"
fi

if [[ $REUSE -eq 1 ]]; then
  say "检测到已存在的登录态，跳过拷贝直接启动（要重新拷用 --reset）"
  n_ok="跳过"
  n_fail=0
  size=$(du -sh "$DEST" 2>/dev/null | cut -f1)
else

# ---------- 拷贝最小 profile ----------
rm -rf "$DEST"
mkdir -p "$DEST/${PROFILE}/Network"

n_ok=0
n_fail=0
copy_one() {
  local from="$1" to="$2"
  [[ -e "$from" ]] || return 0
  mkdir -p "$(dirname "$to")"
  if cp -f "$from" "$to" 2>/tmp/chrome_copy_err; then
    n_ok=$((n_ok+1))
  else
    n_fail=$((n_fail+1))
    say "   [失败] $(basename "$from")：$(cat /tmp/chrome_copy_err)"
  fi
}

copy_one "$SRC/Local State" "$DEST/Local State"
copy_one "$SRC/${PROFILE}/Preferences" "$DEST/${PROFILE}/Preferences"
copy_one "$SRC/${PROFILE}/Secure Preferences" "$DEST/${PROFILE}/Secure Preferences"
copy_one "$SRC/${PROFILE}/Login Data" "$DEST/${PROFILE}/Login Data"

# cookies 可能在新路径 Network/ 也可能在旧路径根目录，两处都试
for c in "Network/Cookies" "Cookies"; do
  [[ -f "$SRC/${PROFILE}/${c}" ]] && copy_one "$SRC/${PROFILE}/${c}" "$DEST/${PROFILE}/${c}"
done
# cookie 的旁支文件（SQLite journal），缺了会导致新实例读不出会话
for c in "Network/Cookies-journal" "Cookies-journal"; do
  [[ -f "$SRC/${PROFILE}/${c}" ]] && copy_one "$SRC/${PROFILE}/${c}" "$DEST/${PROFILE}/${c}"
done

for d in "Local Storage" "Session Storage"; do
  if [[ -d "$SRC/${PROFILE}/${d}" ]]; then
    if rsync -a "$SRC/${PROFILE}/${d}" "$DEST/${PROFILE}/" 2>/tmp/chrome_rsync_err; then
      n_ok=$((n_ok+1))
    else
      n_fail=$((n_fail+1))
      say "   [失败] ${d}：$(cat /tmp/chrome_rsync_err)"
    fi
  fi
done

size=$(du -sh "$DEST" 2>/dev/null | cut -f1)
say "拷贝结果：成功 ${n_ok} 项，失败 ${n_fail} 项，体积 ${size:-未知}"
fi

has_cookie=0
for c in "$DEST/${PROFILE}/Network/Cookies" "$DEST/${PROFILE}/Cookies"; do
  [[ -s "$c" ]] && has_cookie=1 && break
done

if [[ $has_cookie -eq 0 ]]; then
  say ""
  say "[错误] 这个资料里没有 cookie 文件，登录态带不过去，停止启动。"
  say "       两个可能："
  say "       a) 你登录 Reddit 用的是另一个资料，换成它再试"
  say "       b) 这个资料确实没登录过 Reddit，先在原版 Chrome 里登一次"
  exit 1
fi

# ---------- 启动 ----------
# 先收掉自己上一次的实例，避免端口占用
stop_old

if curl -s --max-time 1 "http://127.0.0.1:${PORT}/json/version" >/dev/null 2>&1; then
  say "[错误] 端口 ${PORT} 被其它程序占用（不是本脚本起的 Chrome）"
  say "       换端口：PORT=9223 bash $0"
  exit 1
fi

say ""
say "启动 Chrome（调试端口 ${PORT}）..."
"$CHROME" \
  --user-data-dir="$DEST" \
  --profile-directory="$PROFILE" \
  --remote-debugging-port="${PORT}" \
  --no-first-run \
  --no-default-browser-check \
  "https://www.reddit.com/" >/dev/null 2>&1 &

# ---------- 验证 ----------
ok=0
for _ in $(seq 1 30); do
  if curl -s --max-time 1 "http://127.0.0.1:${PORT}/json/version" >/dev/null 2>&1; then ok=1; break; fi
  sleep 0.5
done

say ""
if [[ $ok -eq 1 ]]; then
  say "✅ 成功：调试端口已就绪"
  curl -s "http://127.0.0.1:${PORT}/json/version" | python3 -c "
import json,sys
d=json.load(sys.stdin)
print('   浏览器:', d.get('Browser'))
print('   调试地址:', d.get('webSocketDebuggerUrl'))
"
  say ""
  say "   已打开的标签："
  curl -s "http://127.0.0.1:${PORT}/json" | python3 -c "
import json,sys
for t in json.load(sys.stdin):
    if t.get('type')=='page': print('   -', t.get('title','')[:50], '|', t.get('url','')[:70])
"
  say ""
  say "   请在打开的窗口里确认 Reddit 是否已登录；没登录说明这个资料本来就没登。"
else
  say "❌ 失败：端口没起来"
  say "   试试：bash $0 --stop 后重新运行，或换一个资料。"
  exit 1
fi