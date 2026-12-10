# backend · 后端服务

FastAPI 模块化单体（同步 SQLAlchemy 2 + psycopg 3）。接口分两组：`/api/mp/*` 给小程序（经学校公网入口开放），`/api/admin/*` 给管理端（只在校内网），两组鉴权彼此独立。

## 目录

```
app/
  main.py            应用入口，create_app()
  core/              配置、数据库连接、ORM 公共部件、统一错误格式、密码哈希
  models.py          汇总导入全部模型（Alembic 依赖）
  api/health.py      /health 健康检查（含数据库连通性）
  api/mp/            /api/mp/* 路由汇总
  api/admin/         /api/admin/* 路由汇总
  modules/           业务模块：account、report、ticket、notification、config、audit、files
                     各模块的表定义在 <模块>/models.py
  scripts/seed.py    示例数据初始化（仅开发 / 测试环境）
alembic/             数据库迁移
tests/               pytest，连接专用测试库 hazard_test（自动迁移到最新，每个用例后清空）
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

# 3. 建表并写入示例数据（示例账号密码 Hazard@2026）
.venv/bin/alembic upgrade head
.venv/bin/python -m app.scripts.seed

# 4. 启动服务（http://localhost:8000/docs 查看接口文档）
.venv/bin/uvicorn app.main:app --reload

# 测试与代码检查
.venv/bin/pytest                                   # 全部测试
.venv/bin/pytest tests/test_health.py              # 单个文件
.venv/bin/pytest tests/test_errors.py::test_validation_error   # 单个用例
.venv/bin/ruff check . && .venv/bin/ruff format --check .
```

## 数据库迁移

```bash
# 改了 app/modules/*/models.py 后生成迁移（生成后务必人工检查）
.venv/bin/alembic revision --autogenerate -m "说明"
.venv/bin/alembic upgrade head        # 升级到最新
.venv/bin/alembic downgrade -1        # 回退一步
.venv/bin/alembic check               # 检查模型与迁移是否一致
```

- 新模型要在 `app/models.py` 里导入，否则 Alembic 看不到。
- 枚举存为 VARCHAR（`app.core.orm.str_enum`），增加取值不需要迁移。
- 自动生成识别不了的内容（扩展、触发器）手工写进迁移，见首次迁移。
- `tests/test_migrations.py` 会检查模型与迁移一致，并验证可以回退再升级。

## 生产镜像与依赖锁定

- 生产镜像见 `Dockerfile`（`python:3.13-slim`，非 root 用户运行，启动时先 `alembic upgrade head`），编排和运维见 `deploy/README.md`。
- 镜像按 `requirements.lock` 安装精确版本，它必须与本地 venv 中跑过测试的版本一致（`tests/test_requirements_lock.py` 会检查）。
- 改了 `pyproject.toml` 的依赖后：在 venv 中 `pip install -e ".[dev]"` 并跑通测试，再按以下步骤重新生成锁定文件：
  1. 在一个临时的干净 venv 中执行 `pip install .`，得到运行时依赖的包名清单。
  2. 版本取本地开发 venv 中实际安装的版本，写回 `requirements.lock`。
  3. 文件里不能出现 pytest、ruff 等开发依赖。

## 登录与权限

| 端 | 登录 | 凭证有效期 |
|---|---|---|
| 小程序 `/api/mp` | `POST /auth/login {code}`：已绑定返回 `access_token`；未绑定返回 `bind_token`，再 `POST /auth/bind` 用学工号 + 密码绑定（初始密码须同时修改） | 30 天，过期后重新调 login 自动续期 |
| 管理端 `/api/admin` | `POST /auth/login {staff_no, password}`，仅调度员、系统管理员 | 8 小时 |

- 凭证是 JWT，`aud` 区分 `mp` / `admin` / `mp-bind`，两端互不通用。改密码、解绑时 `token_version` 加 1，旧凭证立即失效。
- 连续 5 次密码错误锁定 15 分钟；未知学工号与密码错误返回相同提示。
- 接口依赖（`app/api/deps.py`）：业务接口用 `mp_user` / `admin_user`（要求已改初始密码），按角色用 `require_roles(Role.X)`。
- 可见范围与匿名规则集中在 `app/modules/ticket/policy.py`：列表查询用 `ticket_scope(user, viewpoint)` 过滤，上报人显示用 `reporter_view()`，照片用 `can_view_photos()`。
- 本地开发时微信登录为模拟实现：`code` 写成 `mock:<设备标识>`，openid 固定为该标识。

## 文件与外部适配

- 外部系统都在 `app/adapters/`：`wechat`（code 换 openid）、`storage`（本地磁盘）、`sms`（模拟）、`safety_brain`（安全脑，未对接）、`twin`（孪生，未对接）。拿到对方文档后只替换实现。
- 照片：`POST /api/mp/files` 上传（按文件头识别 JPG / PNG / WEBP，≤2MB），返回文件标识；读取 `GET /api/{mp|admin}/files/{id}`，带登录凭证或 `?sig=` 签名。签名由 `app.modules.files.service.file_url()` 在检查权限后生成。
- 短信：业务中调 `notification.sms.queue_sms()` 写待发送记录（与业务同事务），定时任务每 30 秒发送；失败重试 3 次（1 / 5 / 15 分钟），结果记入 `sms_logs`。
- 定时任务（`app/core/scheduler.py`）随服务启动：短信发送、待反馈超时自动归档。`SCHEDULER_ENABLED=false` 可关闭（测试中关闭）。

## 工单状态与事件

- 工单的一切变化都经 `app/modules/ticket/service.py`（提交上报经 `app/modules/report/service.py`），不要在别处直接改 `Ticket.status`。
- 合法流转表在 `app/modules/ticket/state_machine.py`；服务层负责权限和数据范围（本部门、本人、接单人）。
- 每次操作写一条 `TicketEvent` 并发布 `TicketChanged`。订阅方式：

```python
from app.core.events import bus
from app.modules.ticket.events import TicketChanged

bus.subscribe(TicketChanged, handler)  # 事务内：handler(session, event)，写库用
bus.subscribe(TicketChanged, handler, after_commit=True)  # 提交后：handler(event)，调外部系统用
```

- 服务函数只 flush 不 commit，事务由接口层提交；并发修改同一工单时抛 `TicketConflictError`（409）。

## 统一错误格式

```json
{"error": {"code": "NOT_FOUND", "message": "工单不存在", "details": null}}
```

业务代码抛出 `app.core.errors` 里的 `AppError` 及其子类（`NotFoundError`、`ForbiddenError`、`ConflictError` 等），不要直接返回错误响应。未处理的异常统一返回 500，不泄露内部信息。
