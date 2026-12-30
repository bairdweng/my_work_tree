#!/usr/bin/env bash
# [!] 浏览器口径：默认采集一律用豆包内置浏览器(bib)，禁止启动本地 Chrome/任何外部浏览器；本脚本走本地 Chrome 调试实例，仅当用户当次明确要求用本地 Chrome/调试实例/脚本时才可运行。
# 一句话入口：检查环境 → 启动带调试端口的 Chrome → 打开 Reddit。
#
#   bash start.sh                # 自动选资料
#   bash start.sh 2              # 指定第 2 个资料
#   bash start.sh --loop         # 起完保持前台（默认就是这样，Ctrl+C 退出）
#
# 需要在「终端」里跑，不要 sudo。

set -uo pipefail

DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

RESET=0
SKIP_SETUP=0
ARGS=()
for a in "$@"; do
  case "$a" in
    --reset)      RESET=1 ;;
    --skip-setup) SKIP_SETUP=1 ;;
    *)            ARGS+=("$a") ;;
  esac
done
export RESET

if [[ $SKIP_SETUP -eq 1 ]]; then
  printf '== 跳过环境自检（--skip-setup）==\n'
elif ! bash "$DIR/setup.sh"; then
  printf '\n⚠️  环境自检未通过，继续尝试用现有环境启动浏览器\n'
fi

printf '\n== 启动浏览器 ==\n'
if [[ ${#ARGS[@]} -eq 0 ]]; then
  bash "$DIR/open_chrome_debug.sh"
else
  bash "$DIR/open_chrome_debug.sh" "${ARGS[0]}"
fi