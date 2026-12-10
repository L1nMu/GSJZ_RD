# 后端生产镜像。构建：在仓库根目录 docker compose -f deploy/docker-compose.yml build
FROM python:3.13-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    TZ=Asia/Shanghai \
    APP_ENV=prod \
    STORAGE_DIR=/data/storage

WORKDIR /app

# 先装锁定版本的依赖，代码改动时可复用这一层缓存
COPY requirements.lock .
RUN pip install -r requirements.lock

COPY alembic.ini ./
COPY alembic ./alembic
COPY app ./app
RUN useradd --system --uid 10001 --home-dir /app hazard \
    && mkdir -p /data/storage \
    && chown hazard:hazard /data/storage

COPY docker-entrypoint.sh /usr/local/bin/docker-entrypoint.sh
RUN chmod 755 /usr/local/bin/docker-entrypoint.sh

USER hazard
EXPOSE 8000
VOLUME ["/data/storage"]

HEALTHCHECK --interval=15s --timeout=5s --start-period=30s --retries=3 \
    CMD python -c "import urllib.request,sys; sys.exit(0 if urllib.request.urlopen('http://127.0.0.1:8000/health', timeout=4).status == 200 else 1)"

ENTRYPOINT ["docker-entrypoint.sh"]
