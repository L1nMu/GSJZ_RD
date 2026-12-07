# backend · 后端服务

FastAPI 模块化单体（同步 SQLAlchemy 2 + psycopg 3）。接口分两组：`/api/mp/*` 给小程序（经学校公网入口开放），`/api/admin/*` 给管理端（只在校内网），两组鉴权彼此独立。

## 目录

```
app/
  main.py            应用入口，create_app()
  core/              配置、数据库连接、统一错误格式
  api/health.py      /health 健康检查（含数据库连通性）
  api/mp/            /api/mp/* 路由汇总
  api/admin/         /api/admin/* 路由汇总
  modules/           业务模块：account、report、ticket、notification、config、audit
tests/               pytest，连接专用测试库 hazard_test
```

## 本地开发

以下命令在 `backend/` 目录执行，需要 Python 3.13 和 Docker Desktop。

```bash
# 1. 启动开发数据库（PostGIS，含测试库 hazard_test）——在仓库根目录执行
docker compose -f deploy/docker-compose.dev.yml up -d --wait

# 2. 建虚拟环境、装依赖（首次）
python3.13 -m venv .venv
.venv/bin/pip install -e ".[dev]"
cp .env.example .env

# 3. 启动服务（http://localhost:8000/docs 查看接口文档）
.venv/bin/uvicorn app.main:app --reload

# 测试与代码检查
.venv/bin/pytest                                   # 全部测试
.venv/bin/pytest tests/test_health.py              # 单个文件
.venv/bin/pytest tests/test_errors.py::test_validation_error   # 单个用例
.venv/bin/ruff check . && .venv/bin/ruff format --check .
```

## 统一错误格式

```json
{"error": {"code": "NOT_FOUND", "message": "工单不存在", "details": null}}
```

业务代码抛出 `app.core.errors` 里的 `AppError` 及其子类（`NotFoundError`、`ForbiddenError`、`ConflictError` 等），不要直接返回错误响应。未处理的异常统一返回 500，不泄露内部信息。
