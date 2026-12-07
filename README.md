# 全员隐患上报与处置系统

校园隐患"上报—受理—处置—反馈—归档"闭环系统：师生用微信小程序即拍即报，调度员在 Web 管理端派单，责任部门处置人员在小程序里处置，结果回给上报人。

需求以 [docs/MVP产品设计文档.md](docs/MVP产品设计文档.md) 为准。

## 目录结构

| 目录 | 内容 | 技术栈 |
|---|---|---|
| `backend/` | 后端服务，接口分 `/api/mp/*`（小程序）和 `/api/admin/*`（管理端）两组 | Python 3.13、FastAPI、SQLAlchemy 2、Alembic、pytest |
| `admin/` | Web 管理端，只在校内网访问 | Vue 3、Vite、TypeScript、Element Plus |
| `miniprogram/` | 微信小程序（上报人和处置人员共用） | uni-app（Vue 3 + TS，命令行工程） |
| `deploy/` | 部署编排：Docker Compose、Nginx 配置、环境变量示例 | Docker Compose、PostgreSQL + PostGIS、MinIO |
| `docs/` | 产品方案和 MVP 设计文档 | — |

## 开发环境

- Python 3.13（后端用 venv + pip）
- Node.js 与 npm（管理端、小程序）
- Docker Desktop（本地运行 PostgreSQL + PostGIS 和 MinIO）
- 微信开发者工具（导入 `miniprogram/dist/dev/mp-weixin` 预览）

各部分的安装、启动和测试命令会在工程搭好后补充到本文件和 `CLAUDE.md`。
