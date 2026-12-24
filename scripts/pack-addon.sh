#!/usr/bin/env bash
# 把项目打成可以直接丢进 HA /addons 的干净目录
# 注意：现在拷的是前端源码，dist 由 HA 构建镜像时用 Node 阶段现打（见 Dockerfile），
# 本机不需要先 npm run build。
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
OUT="$ROOT/.build/addon"

rm -rf "$OUT"
mkdir -p "$OUT"
cp "$ROOT/config.yaml" "$ROOT/Dockerfile" "$ROOT/.dockerignore" "$OUT/"

cp -r "$ROOT/backend" "$OUT/backend"
rm -rf "$OUT/backend/.venv" "$OUT/backend/data" "$OUT/backend/__pycache__"

mkdir -p "$OUT/frontend"
# 前端要源码和 lock，不要本机的 node_modules / dist / 环境文件
(cd "$ROOT/frontend" && tar cf - \
  --exclude=node_modules --exclude=dist --exclude=.vscode --exclude=.env --exclude='.env.*' .) \
  | (cd "$OUT/frontend" && tar xf -)

echo "打包完成：$OUT"
echo "把它复制到 HA 的 /addons/bigger 即可"
