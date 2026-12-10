#!/usr/bin/env bash
# 把打包好的加载项推到 HA：上传 → 解包 → apps reload → update → restart → 探活 → 打印版本。
#
# 用法（复制到 <project>/scripts/deploy-ha.sh）：
#   HA_HOST='admin@192.168.50.5' HA_PASS='***' bash scripts/deploy-ha.sh
#   HA_HOST='admin@192.168.50.5' HA_PASS='***' bash scripts/deploy-ha.sh /path/to/app.tgz
#
# 依赖：HA OS + SSH 加载项（admin 用户 + sudo 免密或密码）。不需要 sftp、不需要 docker。
# 注意：密码只用于本次 SSH，不落盘；askpass 脚本用完即删。
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
HOST="${HA_HOST:?请传 HA_HOST=admin@<host>}"
PASS="${HA_PASS:?请传 HA_PASS=<SSH 密码>}"

SLUG="$(grep -m1 '^slug:' "$ROOT/config.yaml" | cut -d: -f2- | tr -d ' "\r' | tr -d "'")"
VERSION="$(grep -m1 '^version:' "$ROOT/config.yaml" | cut -d: -f2- | tr -d ' "\r' | tr -d "'")"
# 探活端口：优先 ingress_port，其次 ports 的第一条映射
PORT="$(grep -m1 '^ingress_port:' "$ROOT/config.yaml" | cut -d: -f2- | tr -d ' "\r' | tr -d "'")"
[ -n "$PORT" ] || PORT="$(grep -m1 '^[[:space:]]*[0-9]\+/tcp:' "$ROOT/config.yaml" | sed 's/^[[:space:]]*\([0-9]\+\)\/tcp:.*/\1/')"
LOCAL_NAME="local_$SLUG"

TGZ="${1:-$ROOT/.build/$SLUG.tgz}"
[ -f "$TGZ" ] || { echo "缺上传包：$TGZ（先跑 scripts/pack-addon.sh）" >&2; exit 1; }

BARE_HOST="${HOST#*@}"
TMP="$(mktemp -d)"
trap 'rm -rf "$TMP"' EXIT

# 密码非交互：SSH_ASKPASS 而不是 sshpass，Windows 的 Git Bash 也能用
printf '#!/bin/sh\nprintf "%%s\\n" "$HA_PASS"\n' > "$TMP/askpass"
chmod +x "$TMP/askpass"
export HA_PASS="$PASS" SSH_ASKPASS="$TMP/askpass" SSH_ASKPASS_REQUIRE=force DISPLAY=:0

SSH_OPTS=(-o PreferredAuthentications=password -o PubkeyAuthentication=no
          -o NumberOfPasswordPrompts=1 -o StrictHostKeyChecking=accept-new
          -o ConnectTimeout=8)

remote() { ssh "${SSH_OPTS[@]}" "$HOST" "$@"; }
# sudo -S 从 stdin 读密码；命令里不要出现单引号
asroot() { printf '%s\n' "$PASS" | ssh "${SSH_OPTS[@]}" "$HOST" "sudo -S bash -c \"$1\""; }

echo "==> 目标 $LOCAL_NAME  v$VERSION  端口 $PORT"
echo "==> 上传 $(du -h "$TGZ" | cut -f1)"
remote "cat > /tmp/$SLUG.tgz" < "$TGZ"

echo "==> 解包到 /addons/$SLUG"
# 只替换代码目录，保留目录本身（Supervisor 认的是 /addons/<slug>/config.yaml）
asroot "mkdir -p /addons/$SLUG; rm -rf /addons/$SLUG/backend /addons/$SLUG/frontend; tar xzf /tmp/$SLUG.tgz -C /addons/$SLUG; chown -R root:root /addons/$SLUG; grep -m1 ^version /addons/$SLUG/config.yaml"

echo "==> 取 SUPERVISOR_TOKEN"
TOKEN="$(printf '%s\n' "$PASS" | ssh "${SSH_OPTS[@]}" "$HOST" \
  'sudo -S cat /run/s6/container_environment/SUPERVISOR_TOKEN' | tr -d '\r\n')"
[ -n "$TOKEN" ] || { echo "拿不到 SUPERVISOR_TOKEN：确认 SSH 用户能 sudo" >&2; exit 1; }

# 关键：sudo 会清空环境，ha CLI 必须显式带上 token，否则 unauthorized
hactl() { printf '%s\n' "$PASS" | ssh "${SSH_OPTS[@]}" "$HOST" \
  "sudo -S env SUPERVISOR_TOKEN='$TOKEN' ha $*"; }

echo "==> 刷新商店缓存（本地仓库的可用版本记在 store 里，apps reload 不刷它）"
hactl store reload >/dev/null 2>&1 || { sleep 3; hactl store reload >/dev/null 2>&1 || echo "   （store reload 失败，继续；下面会核对 version_latest）"; }

# 给 Supervisor 一点时间写完缓存，然后确认它真的看见新版本了
LATEST=""
for _ in 1 2 3 4 5; do
  LATEST="$(hactl apps info "$LOCAL_NAME" 2>/dev/null | grep -m1 '^version_latest:' | cut -d: -f2- | tr -d ' \r' || true)"
  [ "$LATEST" = "$VERSION" ] && break
  sleep 2
done
echo "   version_latest = ${LATEST:-未知}（目标 $VERSION）"

echo "==> 更新镜像"
# 必须用 update：rebuild 会沿用 Supervisor 内存里的旧 config，版本号不生效
hactl apps update "$LOCAL_NAME" || echo "   （没有可更新版本，继续）"
hactl apps restart "$LOCAL_NAME" || echo "   （重启失败，稍后看日志）"

echo "==> 版本核对"
hactl apps info "$LOCAL_NAME" 2>/dev/null | grep -iE '^version' | head -2 || true

echo "==> 探活"
for i in $(seq 1 12); do
  code="$(curl -s -m 6 -o /dev/null -w '%{http_code}' "http://$BARE_HOST:$PORT/health" || true)"
  [ "$code" = "200" ] && break
  sleep 3
done
echo "   http://$BARE_HOST:$PORT/health -> ${code:-fail}"

echo "==> 前端资源 hash（应与本地 dist/assets 一致）"
curl -s -m 6 "http://$BARE_HOST:$PORT/" | grep -o 'assets/index-[^"]*' || echo "   （取不到首页）"

echo "==> 完成"
