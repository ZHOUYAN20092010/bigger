# 默认用 DaoCloud 镜像，绕开这台机器连不上 Docker Hub 的问题。
# 想回官方只改这两行：docker.io/library/python:3.13-slim / docker.io/library/node:22-alpine
ARG BUILD_FROM=docker.m.daocloud.io/library/python:3.13-slim
ARG BUILD_NODE=docker.m.daocloud.io/library/node:22-alpine

# ---- 阶段 1：在容器里构建前端 ----
# frontend/dist 不进 git（见 .gitignore），HA 上安装 / 更新加载项时现场构建，
# 所以只要 push 了源码（或本机没先 npm run build），镜像里也能拿到最新页面。
FROM ${BUILD_NODE} AS frontend-build
WORKDIR /build
# 国内直连 npmjs 慢且常超时，走 npmmirror
ENV npm_config_registry=https://registry.npmmirror.com \
    npm_config_audit=false \
    npm_config_fund=false
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci
COPY frontend/ ./
RUN npm run build

# ---- 阶段 2：运行时 ----
FROM ${BUILD_FROM}

ENV PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_INDEX_URL=https://pypi.tuna.tsinghua.edu.cn/simple \
    PORT=8102 \
    DB_PATH=/data/bigger.db \
    MEDIA_DIR=/data/media \
    STATIC_DIR=/app/static

WORKDIR /app

COPY backend/requirements.txt /app/requirements.txt
RUN pip install --no-cache-dir -r /app/requirements.txt

COPY backend /app/backend
COPY --from=frontend-build /build/dist /app/static

EXPOSE 8102

CMD ["python", "/app/backend/app.py"]
