# 旧识 V2 —— 多阶段最小可部署镜像
#
# 设计约束：
#   1. 多阶段构建：Stage 1 用 node:22-slim 编译 Plan E 前端（frontend/ -> app/views/），
#      运行时镜像（python:3.13-slim）不携带 Node.js 与 node_modules。
#   2. 运行时内置 ffmpeg（支撑 watch_video 短视频抽帧）；密钥绝不烘进镜像，
#      通过 `--env-file .env` 或环境变量注入（隐私与运行时文件由 .dockerignore 隔离）。
#   3. 持久化目录 `/data` 必须挂载卷：memory_v2.db / accounts.db / kernel.json /
#      settings.json / users/ / logs/ 均落盘于此。
#
# 用法：
#   docker build -t old-acquaintance .
#   docker run -p 8765:8765 --env-file .env -v wb-data:/data \
#     -e WB_AUTH_REQUIRED=1 old-acquaintance
#
# ⚠ 对外提供服务前必须设置 `WB_AUTH_REQUIRED=1`；如需远程访问管理设置接口，请额外配置
#   `WB_ADMIN_TOKEN` 并通过 `X-Admin-Token` 请求头传递。

# ===== Stage 1: 编译 Plan E 前端（React 19 + Vite + Tailwind v4）=====
FROM node:22-slim AS frontend-builder

WORKDIR /build

COPY package.json package-lock.json ./
RUN npm ci

COPY frontend ./frontend
RUN npm run build:frontend


# ===== Stage 2: Python 3.13 运行时 + ffmpeg =====
FROM python:3.13-slim

# 时区用于本地对话时间感知与未完话头/记忆时间距计算
ENV TZ=Asia/Shanghai \
    PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    DATA_DIR=/data \
    HOST=0.0.0.0 \
    PORT=8765

WORKDIR /app

# 安装 ffmpeg（短视频抽帧依赖），清理 apt 缓存保持镜像精简
RUN apt-get update \
    && apt-get install -y --no-install-recommends ffmpeg \
    && rm -rf /var/lib/apt/lists/*

# 先装依赖再拷业务代码以充分利用构建缓存
COPY requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt

COPY app ./app
COPY web.py README.md ./
RUN rm -rf ./app/views
COPY --from=frontend-builder /build/app/views ./app/views

# 创建非 root 运行用户与数据卷目录
RUN groupadd --system appuser \
    && useradd --system --gid appuser --home-dir /app --shell /usr/sbin/nologin appuser \
    && mkdir -p /data \
    && chown -R appuser:appuser /app /data

USER appuser

VOLUME ["/data"]

EXPOSE 8765

HEALTHCHECK --interval=30s --timeout=5s --start-period=15s --retries=3 \
    CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8765/api/healthz', timeout=3)" || exit 1

CMD ["python", "-m", "uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8765"]
