#!/bin/sh
# 启动前先把数据库迁移到最新版本，再启动服务。
set -e

if [ "$#" -gt 0 ]; then
    # 允许运行一次性命令，如：docker compose run --rm backend alembic current
    exec "$@"
fi

alembic upgrade head

# 只有 Nginx 能访问后端（后端不映射端口），因此信任其转发的客户端 IP。
# 定时任务随进程启动，默认单进程，避免多进程重复执行定时任务。
exec uvicorn app.main:app \
    --host 0.0.0.0 --port 8000 \
    --workers "${UVICORN_WORKERS:-1}" \
    --proxy-headers --forwarded-allow-ips '*' \
    --no-server-header
