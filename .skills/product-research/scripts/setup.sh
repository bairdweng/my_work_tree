#!/usr/bin/env bash
# [!] 浏览器口径：默认采集一律用豆包内置浏览器(bib)，禁止启动本地 Chrome/任何外部浏览器；本脚本走本地 Chrome 调试实例，仅当用户当次明确要求用本地 Chrome/调试实例/脚本时才可运行。
# 环境自检与安装。幂等，重复跑无副作用。
# 需要在「终端」里跑，不要 sudo。

set -uo pipefail

HARNESS="${REDDIT_HARNESS_DIR:-$HOME/.reddit-harness}"
VENV="${REDDIT_VENV:-$HARNESS/venv}"
CHROME_MAC="/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"
CHROME_SRC="$HOME/Library/Application Support/Google/Chrome"

say() { printf '%s\n' "$*"; }
ok() { say "  ✅ $*"; }
bad() { say "  ❌ $*"; }

say "== product-research 环境检查 =="

# ---------- 1. Python（优先高版本，3.9 太老容易要现场编译依赖）----------
PY=""
for c in /opt/homebrew/bin/python3.12 /opt/homebrew/bin/python3.13 /opt/homebrew/bin/python3.11 \
         /usr/local/bin/python3.12 /usr/local/bin/python3.13 /usr/local/bin/python3.11 \
         python3.12 python3.13 python3.11 python3; do
  if command -v "$c" >/dev/null 2>&1; then PY="$c"; break; fi
done
if [[ -z "$PY" ]]; then
  bad "没找到 python3，请先装（brew install python@3.12）"
  exit 1
fi
PYVER=$("$PY" -c 'import sys;print("%d.%d"%sys.version_info[:2])' 2>/dev/null)
ok "Python: $("$PY" -V 2>&1) ($PY)"
if [[ "${PYVER%%.*}" -eq 3 && "${PYVER##*.}" -lt 10 ]]; then
  say "  ⚠️  Python ${PYVER} 偏老，依赖可能要现场编译，安装会慢几分钟"
  say "     想快一点：brew install python@3.12，然后删掉 $VENV 重跑"
fi

# ---------- 2. 虚拟环境 ----------
NEED_BUILD=0
if [[ -x "$VENV/bin/python" ]]; then
  VVER=$("$VENV/bin/python" -c 'import sys;print("%d.%d"%sys.version_info[:2])' 2>/dev/null || echo "0.0")
  if "$VENV/bin/python" -c "import playwright" >/dev/null 2>&1; then
    # 能跑就不重建：Python 版本新旧与可用性无关，只提示不动作
    ok "虚拟环境已存在: $VENV (Python ${VVER})"
    [[ "${VVER##*.}" -lt 10 && "${PYVER##*.}" -ge 10 ]] && \
      say "  ℹ️  系统里有更新的 Python ${PYVER}，但现有环境可用，跳过重建（要重建手动删 ${VENV}）"
  elif [[ ! -w "$VENV" ]]; then
    bad "虚拟环境不可用且不可写：$VENV"
    say "     解决：赋予写权限，或设 REDDIT_HARNESS_DIR 指到可写目录"
    exit 1
  else
    say "  现有虚拟环境跑不了 playwright，用 Python ${PYVER} 重建"
    NEED_BUILD=1
  fi
fi
if [[ ! -x "$VENV/bin/python" || $NEED_BUILD -eq 1 ]]; then
  say "  创建虚拟环境: ${VENV}（Python ${PYVER}）"
  mkdir -p "$HARNESS" || { bad "无法创建 ${HARNESS}（权限问题）"; exit 1; }
  if [[ -e "$VENV" && ! -w "$VENV" ]]; then
    bad "无写权限，不能重建：$VENV（未做任何删除）"
    exit 1
  fi
  rm -rf "$VENV"
  if ! "$PY" -m venv "$VENV" 2>/tmp/rph_venv_err; then
    bad "创建虚拟环境失败: $(tail -2 /tmp/rph_venv_err)"
    exit 1
  fi
  ok "虚拟环境已创建"
fi

# ---------- 3. Playwright ----------
if "$VENV/bin/python" -c "import playwright" >/dev/null 2>&1; then
  VER=$("$VENV/bin/python" -c "
from importlib.metadata import version
print(version('playwright'))" 2>/dev/null)
  ok "Playwright 已安装${VER:+ (v$VER)}"
else
  say "  安装 Playwright（只装库，不下载浏览器，约 40MB，1–3 分钟）..."
  MIRROR="https://pypi.tuna.tsinghua.edu.cn/simple"
  if ! "$VENV/bin/pip" install --upgrade pip -i "$MIRROR" >/dev/null 2>&1; then :; fi
  # 先走国内源并显示进度，失败再回退官方源
  if "$VENV/bin/pip" install --progress-bar on playwright -i "$MIRROR" 2>/tmp/rph_pip_err \
     || "$VENV/bin/pip" install --progress-bar on playwright 2>>/tmp/rph_pip_err; then
    ok "Playwright 安装完成"
  else
    bad "安装失败，最后几行："
    tail -5 /tmp/rph_pip_err | sed 's/^/     /'
    say "     可手动重试：$VENV/bin/pip install playwright -i $MIRROR"
    exit 1
  fi
fi

# ---------- 4. Chrome ----------
if [[ -x "$CHROME_MAC" ]]; then
  ok "Chrome: $("$CHROME_MAC" --version 2>/dev/null)"
else
  bad "没找到 Google Chrome：$CHROME_MAC"
  exit 1
fi

# ---------- 5. 磁盘访问权限 ----------
if head -c 1 "$CHROME_SRC/Local State" >/dev/null 2>&1; then
  ok "可读取 Chrome 配置目录"
else
  bad "读不到 Chrome 配置目录（macOS 权限限制）"
  say "     解决：系统设置 → 隐私与安全性 → 完全磁盘访问权限"
  say "           把当前终端 App 加进去并打开开关，然后 Cmd+Q 退出终端重开"
  exit 1
fi

say ""
say "环境就绪。下一步："
say "  bash $(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)/open_chrome_debug.sh"