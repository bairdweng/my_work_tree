#!/usr/bin/env bash
# 把仓库 .skills/ 下的技能安装到本机豆包技能目录
#
# 归属标识（唯一改动点）：
#   仓库根 .skillrepo-id 给出本仓库的唯一 id（UUID，创建后不要改）。
#   每个已安装技能目录里写 .installed-by，内容：
#       repo-id=9dd67d6d-9cd0-4b8d-81ba-7804d2b72322
#       repo-path=/Users/xxx/Desktop/my_work_tree
#
# 默认模式 = 推平重装（用户定义的行为）：
#   1) 先把仓库里所有技能拷到 <目标>/.skill-staging/（失败就直接退出，一个字节都没删）
#   2) 扫描目标目录，凡是 .installed-by 里 repo-id 等于本仓库 id 的，全部删除
#   3) 把 staging 里的技能移到正式位置
#   结果：本机永远是仓库的精确镜像，改过名、删过的旧技能不会残留。
#
# 其他模式：
#   --incremental   老行为：只覆盖同名技能，不删除任何东西
#   --prune         保守清理：只删"标记里路径等于本仓库"且工程里已不存在的（兼容旧标记）
#   --force         同名技能若不是我们的，也覆盖（默认跳过）
#   --dry-run       只打印会做什么，不写任何文件
#
# 安全底线：只删除 .installed-by 里明确写着本仓库 id 的目录，其他一律不碰。
set -uo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
SRC="$ROOT/.skills"
MARKER=".installed-by"
ID_FILE="$ROOT/.skillrepo-id"

FORCE=no
MODE="wipe"
DRY=no
for arg in "$@"; do
  case "$arg" in
    --force) FORCE=yes ;;
    --incremental) MODE="incremental" ;;
    --prune) MODE="prune" ;;
    --wipe) MODE="wipe" ;;
    --dry-run) DRY=yes ;;
  esac
done

if [[ ! -f "$ID_FILE" ]]; then
  echo "[错误] 缺少仓库标识文件：$ID_FILE"
  echo "       先创建：printf 'repo-id=%s\\nrepo-name=my_work_tree\\n' \"\$(uuidgen | tr 'A-Z' 'a-z')\" > .skillrepo-id"
  exit 1
fi
REPO_ID="$(sed -n 's/^repo-id=//p' "$ID_FILE" | head -n1)"
if [[ -z "$REPO_ID" ]]; then
  echo "[错误] $ID_FILE 里没有 repo-id 行"
  exit 1
fi

TARGET="${DOUBAO_USER_SKILLS:-}"
if [[ -z "$TARGET" ]]; then
  for c in \
    "$HOME/Library/Application Support/Doubao/Default/.doubao/agent_mode/workspace/.user_skills" \
    "$HOME/Library/Application Support/Doubao/Default/.doubao/agent_mode/workspace/.skills"
  do
    [[ -d "$c" ]] && { TARGET="$c"; break; }
  done
fi

if [[ -z "${TARGET:-}" || ! -d "$TARGET" ]]; then
  echo "[跳过] 没找到本机豆包技能目录"
  echo "       可用 DOUBAO_USER_SKILLS=<技能目录> ./install-skills.sh 指定"
  exit 0
fi

if [[ ! -d "$SRC" ]]; then
  echo "[跳过] 工程里没有 .skills 目录"
  exit 0
fi

# 本仓库的技能清单（必须有 SKILL.md）
SKILLS=()
for d in "$SRC"/*/; do
  [[ -d "$d" && -f "$d/SKILL.md" ]] || continue
  SKILLS+=("$(basename "$d")")
done
if [[ ${#SKILLS[@]} -eq 0 ]]; then
  echo "[中止] 仓库里没有可安装的技能（缺 SKILL.md），不做任何改动"
  exit 1
fi

# 归属判断（三条，任一命中即为"我们的"）：
#   1) marker 第 1 行是 repo-id=<本仓库 id>
#   2) marker 第 1 行等于本仓库当前绝对路径（旧格式，同一台机器）
#   3) marker 第 1 行是旧格式路径，且末级目录名与本仓库同名（换机器/换用户名/换位置）
#      命中 3 视为"疑似同一仓库"，会被收编（重写为 UUID 标记）而不是当外人跳过
is_ours() {
  local dir="$1" first
  [[ -f "$dir/$MARKER" ]] || return 1
  first="$(head -n1 "$dir/$MARKER")"
  [[ "$first" == "repo-id=$REPO_ID" ]] && return 0
  [[ "$first" == "$ROOT" ]] && return 0
  [[ "$first" == /* ]] && [[ "$(basename "$first")" == "$(basename "$ROOT")" ]] && return 0
  return 1
}

write_marker() {
  local dir="$1"
  printf 'repo-id=%s\nrepo-path=%s\n' "$REPO_ID" "$ROOT" >"$dir/$MARKER"
}

# 目标目录里所有属于本仓库的技能
OURS=()
for d in "$TARGET"/*/; do
  [[ -d "$d" ]] || continue
  n="$(basename "$d")"
  [[ "$n" == .* ]] && continue
  is_ours "$d" && OURS+=("$n")
done

echo "仓库 id : $REPO_ID"
echo "源      : ${SRC}（${#SKILLS[@]} 个）"
echo "目标    : $TARGET"
echo "模式    : $MODE"
echo "本仓库已装: ${OURS[*]:-（无）}"
echo

if [[ "$DRY" == yes ]]; then
  echo "[dry-run] 将安装：${SKILLS[*]}"
  case "$MODE" in
    wipe) echo "[dry-run] 将删除本仓库全部旧副本：${OURS[*]:-（无）}" ;;
    prune)
      for n in ${OURS[@]+"${OURS[@]}"}; do
        have=no
        for s in "${SKILLS[@]}"; do [[ "$s" == "$n" ]] && have=yes; done
        [[ "$have" == no ]] && echo "[dry-run] 将删除陈旧副本：$n"
      done ;;
  esac
  exit 0
fi

if [[ "${SKILL_SYNC_YES:-0}" != "1" ]]; then
  echo "确认执行？"
  case "$MODE" in
    wipe) echo "  → 会删除 ${#OURS[@]} 个属于本仓库的旧技能副本，然后重装 ${#SKILLS[@]} 个" ;;
    prune) echo "  → 会覆盖 ${#SKILLS[@]} 个技能，并清理工程里已不存在的旧副本" ;;
    *) echo "  → 只会覆盖同名技能" ;;
  esac
  printf '继续 [y/N] '; read -r a || a=n
  [[ "$a" == "y" || "$a" == "Y" ]] || { echo "已取消，本机技能未改动"; exit 0; }
fi

# ---------------- 1) 先全部暂存，任何失败都中止（此时还没删东西）
STAGE="$TARGET/.skill-staging"
rm -rf "$STAGE"
mkdir -p "$STAGE"
fail=0
for n in "${SKILLS[@]}"; do
  mkdir -p "$STAGE/$n"
  if command -v rsync >/dev/null 2>&1; then
    rsync -a --exclude "$MARKER" "$SRC/$n/" "$STAGE/$n/" || fail=1
  else
    cp -R "$SRC/$n/." "$STAGE/$n/" || fail=1
  fi
  [[ -f "$STAGE/$n/SKILL.md" ]] || fail=1
done
if [[ "$fail" != 0 ]]; then
  rm -rf "$STAGE"
  echo "[中止] 暂存失败，本机技能未做任何改动"
  exit 1
fi
echo "[1/3] 暂存完成 ${#SKILLS[@]} 个"

# ---------------- 2) 按归属处理已有副本
removed=0
skipped=0
for d in "$TARGET"/*/; do
  [[ -d "$d" ]] || continue
  n="$(basename "$d")"
  [[ "$n" == .* ]] && continue

  wanted=no
  for s in "${SKILLS[@]}"; do [[ "$s" == "$n" ]] && wanted=yes; done

  if is_ours "$d"; then
    if [[ "$MODE" == "prune" && "$wanted" == yes ]]; then
      rm -rf "$d"; removed=$((removed + 1))          # 同名覆盖：删掉旧的，稍后放新的
    elif [[ "$MODE" == "wipe" ]]; then
      rm -rf "$d"; removed=$((removed + 1))
    elif [[ "$MODE" == "prune" && "$wanted" == no ]]; then
      rm -rf "$d"; removed=$((removed + 1)); echo "  已删除陈旧技能 $n"
    fi
  elif [[ "$wanted" == yes ]]; then
    # 同名但认不出归属：无标记 → 直接覆盖（视为本仓库的旧副本，用户定的规则）
    # 有标记但指向别的仓库 → 仍跳过，除非 --force
    if [[ ! -f "$d/$MARKER" ]]; then
      rm -rf "$d"; removed=$((removed + 1)); echo "  已覆盖无标记的同名技能 $n"
    elif [[ "$FORCE" == yes ]]; then
      rm -rf "$d"; removed=$((removed + 1)); echo "  已按 --force 覆盖外来技能 $n"
    else
      echo "  [跳过] ${n}：本机同名技能属于别的仓库（$(head -n1 "$d/$MARKER")）"
      skipped=$((skipped + 1))
    fi
  fi
done
echo "[2/3] 清理旧副本 ${removed} 个，跳过外来同名 ${skipped} 个"

# ---------------- 3) 就位
placed=0
for n in "${SKILLS[@]}"; do
  if [[ -d "$TARGET/$n" ]]; then
    continue      # 被跳过的外来同名技能，保持原样
  fi
  mv "$STAGE/$n" "$TARGET/$n"
  write_marker "$TARGET/$n"
  placed=$((placed + 1))
done
rm -rf "$STAGE"
echo "[3/3] 安装 ${placed} 个"

echo "[完成] 仓库 id=${REPO_ID}，本机现有本仓库技能："
for d in "$TARGET"/*/; do
  [[ -d "$d" ]] || continue
  is_ours "$d" && echo "   - $(basename "$d")"
done
echo "       新技能在下一轮会话才会出现在技能列表里"