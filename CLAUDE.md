# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

# 注意事项

1. 每次改动完成后，都必须创建一个对应的 Git commit，以便后续追踪和回滚。
2. 每次改动后，都必须编写或更新相关测试，并确保所有测试和验证全部通过。
3. 每次会话中只要有实质进展（决策、完成的步骤、新增或变更的文件、新的待办），就更新 `memory.md`：目标、步骤状态、文件地图、会话记录、待办。更新和对应改动放在同一个 commit 里。

# 跨会话记忆

以下是 `memory.md` 的内容，记录项目目标、当前进度、文件地图和历次会话结论。开始工作前先看这里：

@memory.md

# 项目现状

校园"全员隐患上报与处置系统"：移动端只做**微信小程序**，管理端为 **Web 应用**。**MVP 骨架已搭好**（后端、管理端、小程序、部署编排），下一阶段按设计文档实现业务功能（上报、派单、处置、评价、通知）。

- `docs/MVP产品设计文档.md`：MVP 的范围、角色权限、工单状态机、通知规则、数据模型、网络架构、小程序上线前置条件、验收场景。**写代码前以它为准**，需求有变化时同步更新它。
- `docs/全员隐患上报与处置系统 · 产品方案.pdf`：原始产品方案和 20 条投标参数。PDF 是纯图片（文字已转成图形），Read 工具和 pypdf 都提取不到文字，需要先把页面渲染成图片再看（可在临时 venv 中用 pypdfium2）。
- 各子工程的结构与约定见 `backend/README.md`、`admin/README.md`、`miniprogram/README.md`、`deploy/README.md`。

# 常用命令

本机没有 Homebrew；`docker` 在 `~/.docker/bin`（新终端已在 PATH 中，非登录 shell 里可能要写全路径）。

## 开发数据库（仓库根目录）

```bash
docker compose -f deploy/docker-compose.dev.yml up -d --wait   # PostGIS :5432，账号 hazard/hazard，含测试库 hazard_test
```

## 后端（`backend/` 目录，Python 3.13 venv）

```bash
python3.13 -m venv .venv && .venv/bin/pip install -e ".[dev]" && cp .env.example .env   # 首次
.venv/bin/alembic upgrade head                 # 迁移到最新
.venv/bin/python -m app.scripts.seed           # 示例数据（账号密码 Hazard@2026，可重复运行）
.venv/bin/uvicorn app.main:app --reload        # 启动 http://localhost:8000（/docs 看接口文档）

.venv/bin/pytest                                              # 全部测试（使用 hazard_test 库）
.venv/bin/pytest tests/test_errors.py                         # 单个文件
.venv/bin/pytest tests/test_errors.py::test_validation_error  # 单个用例
.venv/bin/pytest -k "bind"                                    # 按名称过滤
.venv/bin/ruff check . && .venv/bin/ruff format --check .     # 代码检查
.venv/bin/alembic revision --autogenerate -m "说明"            # 改模型后生成迁移（须人工检查）
```

改了 `pyproject.toml` 的依赖后要重新生成 `requirements.lock`（步骤见 `backend/README.md`），否则 `tests/test_requirements_lock.py` 会失败。

## 管理端（`admin/` 目录）

```bash
npm install
npm run dev                                   # http://localhost:5173/admin/ ，/api 代理到 :8000
npm test                                      # 全部测试（vitest）
npx vitest run tests/guard.spec.ts            # 单个文件
npx vitest run -t "须修改初始密码"             # 按用例名过滤
npm run typecheck                             # 类型检查
npm run build                                 # 类型检查 + 打包
```

## 小程序（`miniprogram/` 目录）

```bash
npm install
npm run dev:mp-weixin                         # 开发版（监听），微信开发者工具导入 dist/dev/mp-weixin
VITE_API_BASE=https://<学校域名> npm run build:mp-weixin   # 发布版，必须给 HTTPS 地址
npm test                                      # 全部测试（vitest，模拟 uni）
npx vitest run tests/auth.test.ts             # 单个文件
npx vitest run -t "绑定凭证过期"               # 按用例名过滤
npm run typecheck                             # 类型检查
```

开发版默认用模拟微信登录（code 为 `mock:devtools`），后端须为 `WECHAT_MODE=mock`（开发默认值）。

## 部署（仓库根目录）

```bash
bash deploy/smoke-test.sh                     # 构建并启动整套生产编排、逐项检查后销毁（约几分钟）
docker compose -f deploy/docker-compose.yml --env-file deploy/.env up -d --build --wait   # 正式部署
```

## 提交前的验证

按改动范围运行：后端 `pytest` + `ruff`；管理端 `npm test` + `npm run typecheck`；小程序 `npm test` + `npm run typecheck` + `build:mp-weixin`；改了 Dockerfile、Nginx 或编排文件时运行 `deploy/smoke-test.sh`。

# 已确定的技术方向

- 后端：Python（FastAPI + SQLAlchemy 2 + Alembic），PostgreSQL + PostGIS，照片存本地磁盘（经存储适配接口，以后可换 S3 兼容存储；MinIO 官方镜像已无法获取，故不用），用 Docker Compose 私有化部署在校内。规模约 1.2 万用户，**不引入**微服务、消息队列、Redis。
- 小程序：uni-app（Vue 3 + TS，命令行工程）。`npm run dev:mp-weixin` / `build:mp-weixin` 编译到 `dist/dev|build/mp-weixin`，再导入微信开发者工具预览、上传。**只改源码，不改 `dist/` 产物。** 组件库只能用支持小程序的（如 uni-ui / wot-design-uni），不能用依赖浏览器 DOM 的库。上报人和处置人员共用一个小程序，原生底部导航不能按角色变化，处置入口放在"我的"页。
- 管理端：Vue 3 + Element Plus。
- 测试：pytest。

# 贯穿全局的设计约束

这些约束跨多个模块，改动时容易被破坏：

- **接口按前缀分成两组**：`/api/mp/*` 给小程序，经学校公网入口对外开放；`/api/admin/*` 给管理端，只在校内网访问。两组鉴权彼此独立，不要把管理功能放进 `/api/mp`。
- **上报（Report）和工单（Ticket）分成两张表**，一张工单可以对应多条上报，为后续去重聚合预留。不要合并成一张表。
- **工单状态只能经由状态机流转**：已上报 → 已受理 → 处置中 → 待反馈 → 已归档，另有驳回、撤回、退回、改派、重办（限 1 次）。合法的流转见设计文档 5.3 节。每次流转都写一条 TicketEvent，它是进度时间轴和审计的唯一数据来源。
- **状态变化通过进程内事件发布**，通知、审计等模块订阅事件。后续的积分、超时预警、孪生推送也以新增订阅者的方式加入，不改工单核心代码。
- **匿名 = 对处置人匿名、系统内实名**：上报人必须登录；匿名工单对处置人员和调度员显示"匿名用户"、不显示手机号；只有系统管理员可以查看真实身份，且必须填原因并写审计日志。
- **登录**：小程序用 `wx.login` 换 openid，首次用学工号 + 密码绑定；管理端用学工号 + 密码。学工号是用户唯一标识，统一身份认证（协议未定）以后通过可替换的认证接口接入。
- **外部系统一律走适配接口**：微信 code 换 openid、统一身份认证、短信（学校现有 API，文档未到前用模拟实现）、安全脑 AI 研判、数字孪生落图（都没有文档，MVP 不对接，只预留接口和 `ai_label` 等可空字段）。AI 识别不由本系统开发。
- **照片经后端中转**：小程序用 `wx.uploadFile` 上传到后端，后端经存储适配接口写入磁盘（Docker 卷），存储不对外暴露，照片只能通过鉴权接口读取；`<image>` / `<img>` 用后端签发的短时签名链接。
- 定位用 `wx.getLocation` 取 GCJ-02 坐标，入库时同时保存坐标系。派单以上报人选择的楼栋楼层为准，GPS 坐标只作辅助。
- 隐患类型、楼栋楼层、部门都放在配置表里，不在代码中写死。
