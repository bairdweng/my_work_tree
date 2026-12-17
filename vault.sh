#!/usr/bin/env bash
# secrets/ 明文不入库；仓库只存加密包 secrets.enc.tar.gz（AES-256-CBC + PBKDF2）
#
#   ./vault.sh pack      打包加密 secrets/ → secrets.enc.tar.gz
#   ./vault.sh unpack    解密还原 secrets/（幂等：已解开就跳过）
#
# 密码优先读 .vaultpass（本机，不跟踪）；没有才交互输入。密码丢失则无法还原。
# 往后要加别的凭据，直接放进 secrets/ 再 pack 即可。

set -uo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")"

ENC="secrets.enc.tar.gz"
TMP_TAR="secrets.tar.tmp"
RESTORE_TAR="secrets.restore.tar"
ITER=100000
PASSFILE=".vaultpass"

err() { printf '%s\n' "$*" >&2; }

read_pass() {  # 输出密码到 stdout
  if [ -f "$PASSFILE" ]; then tr -d '\r\n' < "$PASSFILE"; return 0; fi
  if [ -t 0 ]; then
    local p; read -s -r -p "输入 secrets 密码：" p; echo >&2; printf '%s' "$p"; return 0
  fi
  err "缺少 $PASSFILE 且非交互，无法解密"; return 1
}

pack() {
  [ -d secrets ] || { err "本地无 secrets/ 目录"; exit 1; }
  local p1 p2
  if [ -f "$PASSFILE" ]; then
    p1="$(tr -d '\r\n' < "$PASSFILE")"; p2="$p1"
  elif [ -t 0 ]; then
    read -s -r -p "设置密码：" p1; echo
    read -s -r -p "再输一次：" p2; echo
    [ "$p1" == "$p2" ] || { err "两次不一致，已取消"; exit 1; }
    printf '%s' "$p1" > "$PASSFILE"; err "已写入 $PASSFILE"
  else
    err "缺少 $PASSFILE"; exit 1
  fi
  tar -czf "$TMP_TAR" -C secrets . || { err "打包失败"; exit 1; }
  VAULT_PASS="$p1" openssl enc -aes-256-cbc -pbkdf2 -iter "$ITER" -salt \
    -in "$TMP_TAR" -out "$ENC" -pass env:VAULT_PASS \
    || { err "加密失败"; rm -f "$TMP_TAR"; exit 1; }
  rm -f "$TMP_TAR"
  # 记下当前加密包指纹，解包时据此判断是否需要重解
  openssl dgst -sha256 "$ENC" | awk '{print $NF}' > secrets/.unpacked
  err "已生成 ${ENC}（明文 secrets/ 不入库）"
}

unpack() {
  [ -f "${ENC}" ] || { err "仓库无加密包 ${ENC}"; exit 1; }
  local hash; hash="$(openssl dgst -sha256 "$ENC" | awk '{print $NF}')"
  # 已解开且是同一版本才跳过；换了新加密包会重新解，避免旧钥匙残留
  if [ -f secrets/.unpacked ] && [ "$(tr -d '\r\n' < secrets/.unpacked)" = "$hash" ]; then
    err "secrets/ 已是当前版本，跳过"; return 0
  fi

  local p1; p1="$(read_pass)" || exit 1

  VAULT_PASS="$p1" openssl enc -d -aes-256-cbc -pbkdf2 -iter "$ITER" \
    -in "$ENC" -out "$RESTORE_TAR" -pass env:VAULT_PASS \
    || { err "密码错误或加密包损坏，本地 secrets/ 未改动"; rm -f "$RESTORE_TAR"; exit 1; }

  tar -tzf "$RESTORE_TAR" >/dev/null \
    || { err "解密包校验失败，本地 secrets/ 未改动"; rm -f "$RESTORE_TAR"; exit 1; }

  rm -rf secrets && mkdir secrets
  tar -xzf "$RESTORE_TAR" -C secrets || { err "解压失败"; rm -f "$RESTORE_TAR"; exit 1; }
  rm -f "$RESTORE_TAR"
  printf '%s\n' "$hash" > secrets/.unpacked
  err "已还原 secrets/"
}

case "${1:-}" in
  pack) pack ;;
  unpack) unpack ;;
  *) err "用法: ./vault.sh pack | unpack"; exit 1 ;;
esac
