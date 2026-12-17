#!/usr/bin/env bash
# 标准 git 同步封装（已废弃旧的单快照强推模型）
#   ./sync.sh up    拉取(变基) → 提交本地改动 → 推送
#   ./sync.sh down  仅拉取最新
#
# 敏感凭据走加密：先 ./vault.sh pack 生成 secrets.enc.tar.gz，再 ./sync.sh up。

set -uo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")" || exit 1

MODE="${1:-}"

case "$MODE" in
  up)
    git pull --rebase --autostash || { echo "拉取失败，先处理冲突"; exit 1; }
    git add -A
    if git diff --cached --quiet; then
      echo "无改动需提交"
    else
      git commit -m "sync: $(date '+%F %H:%M')" || exit 1
    fi
    git push || { echo "推送失败"; exit 1; }
    echo "已同步（标准 git）"
    ;;
  down)
    git pull --rebase --autostash && echo "已拉取最新"
    ;;
  *)
    echo "用法: ./sync.sh up | down"; exit 1
    ;;
esac
