#!/bin/sh
# 仅在数据卷首次初始化时执行：创建 pytest 专用测试库并启用 PostGIS。
set -e
psql -v ON_ERROR_STOP=1 --username "$POSTGRES_USER" --dbname "$POSTGRES_DB" <<-SQL
	CREATE DATABASE hazard_test OWNER $POSTGRES_USER;
SQL
psql -v ON_ERROR_STOP=1 --username "$POSTGRES_USER" --dbname hazard_test -c "CREATE EXTENSION IF NOT EXISTS postgis;"
