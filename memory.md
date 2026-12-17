# 项目记忆（跨会话交接）

> 用途：让每次新开的会话快速接上进度。每次会话中有实质进展（决策、完成的步骤、新增或变更的文件、新的待办）时更新本文件，并和对应改动一起提交。
> 详细需求以 `docs/MVP产品设计文档.md` 为准；本文件只记录目标、进度、文件地图和会话结论，不重复设计细节。

## 1. 项目目标

- 校园"全员隐患上报与处置系统"：师生用**微信小程序**即拍即报，调度员在 **Web 管理端**派单，责任部门处置人员在小程序里处置，结果回给上报人，形成"上报—受理—处置—反馈—归档"闭环。
- 当前目标：完成 **MVP**——只做最基础的闭环，小程序正式上线；AI、去重、积分、统计、孪生等后续迭代。

## 2. 当前阶段

- **状态：MVP 骨架已完成**（步骤 0–10 全部完成），进入业务功能阶段。
- 推进方式：**每完成一步停下，等用户确认后再做下一步。**
- 下一步：与用户确定业务功能的实现顺序（建议按闭环：小程序上报 → 管理端派单 → 小程序处置 → 反馈评价 → 通知），逐个实现接口和页面。
- 步骤 8 需用户在微信开发者工具中导入 `miniprogram/dist/dev/mp-weixin` 确认页面能正常运行（我无法代为操作）。

## 3. 关键决策（摘要）

| 决策 | 结论 |
|---|---|
| 产品形态 | 移动端只做微信小程序；管理端 Web，只在校内网访问 |
| 技术栈 | 后端 Python（FastAPI、SQLAlchemy 2、Alembic、PostgreSQL + PostGIS、本地磁盘存照片、pytest）；小程序 uni-app（Vue 3 + TS，命令行工程）；管理端 Vue 3 + Element Plus |
| uni-app 与微信开发者工具 | `npm run dev:mp-weixin` / `build:mp-weixin` 生成 `dist/dev|build/mp-weixin`，在开发者工具中导入该目录预览、上传；只改源码不改产物 |
| 登录 | 小程序：`wx.login` 换 openid，首次用学工号 + 密码绑定，之后自动登录；管理端：学工号 + 密码；统一身份认证协议未定，先预留接口 |
| 匿名 | 对处置人匿名，系统内实名 |
| 通知 | 学校现有短信 API + 站内消息 |
| 网络 | 小程序接口 `/api/mp/*` 经学校公网 HTTPS 入口开放；管理端接口 `/api/admin/*` 只在校内网 |
| 文件上传 | 小程序 `wx.uploadFile` 传到后端，后端存本地磁盘（存储适配接口）；不对外，读取需鉴权或短时签名链接 |
| AI / 安全脑 / 孪生 | AI 不自研；安全脑和孪生平台无文档，MVP 只预留适配接口和字段 |
| 规模 | 约 1.2 万师生，单台服务器 + Docker Compose，不用微服务、消息队列、Redis |
| 本地开发环境 | 数据库用 Docker 跑，照片存 `backend/var/storage`；Python 依赖用 venv + pip（不用 uv / poetry） |
| Python 版本 | **3.13**（用户让选最稳定的；本机 3.15 太新，部分依赖可能没有预编译包）。本地 venv 和生产镜像 `python:3.13-slim` 都用 3.13 |
| Git | 直接提交到 `master`，每步一个 commit；远程仓库 `origin` = https://github.com/L1nMu/GSJZ_RD.git ，本地 `master` 推送到远程 `main` |
| 小程序 AppID | 暂无，`manifest.json` 用 `touristappid` 占位 |
| 数据库访问 | **同步** SQLAlchemy 2 + psycopg 3（规模小，同步接口在线程池运行足够；代码和测试更简单） |
| 错误格式 | `{"error": {"code", "message", "details?"}}`，业务代码抛 `AppError` 子类 |
| 测试库 | 开发 Compose 首次初始化时自动建 `hazard_test`（含 PostGIS）；conftest 强制库名以 `_test` 结尾，会话开始时迁移到 head，`db` 夹具每个用例后 TRUNCATE 全部业务表 |
| 数据模型补充 | 在设计文档第 7 节基础上新增：`files` 文件表（UUID 标识）、工单 `version` 乐观锁、`ticket_no_counters` 每日流水、隐患类型 `is_emergency` / `restricted_visibility` 标志、用户 `token_version` 和登录锁定字段；短信模板存 `settings`（`sms_template.<事件>`）；已同步设计文档 |
| 枚举存储 | VARCHAR 存枚举值（`str_enum`），不用 PG 原生枚举 |
| 密码哈希 | argon2-cffi（Argon2id） |
| 楼栋坐标 | 普通经纬度列（GCJ-02），暂不引入 GeoAlchemy2；PostGIS 扩展已启用备用 |
| 状态机分层 | `state_machine.py` 只管"状态 × 操作 → 下一状态"（纯数据）；权限和数据范围在 `ticket/service.py` |
| 事件订阅 | 事务内订阅者 `handler(session, event)` 与流转同事务（失败则整体回滚，用于写消息 / 短信记录 / 审计）；提交后订阅者 `after_commit=True`，失败只记日志（用于外部系统）。真正发短信由定时任务读 `sms_logs` 完成 |
| 修正隐患类型 | 只允许在已上报、已受理（接单前）；派单时可同时修正，记两条事件 |
| 工单号日期 | 按 Asia/Shanghai 本地日期（`app/core/clock.py`） |
| 登录凭证 | PyJWT HS256；`aud` 区分 mp / admin / mp-bind（绑定临时凭证 10 分钟，携带 openid）；`ver` 对应 `token_version`。生产环境强制要求 `JWT_SECRET` ≥32 字节且 `WECHAT_MODE=real`（配置校验） |
| 模拟微信登录 | code 为 `mock:<标识>` 时 openid 固定为该标识（开发者工具每次 code 不同，否则绑定无法保持）；小程序开发版需发送固定 code |
| 登录失败计数 | 认证失败时接口层先提交失败计数和 `login_failed` 审计再抛错（`run_password_auth`） |
| 限定照片可见 | 部门新增 `can_view_restricted`（示例数据中保卫处为 true），不按部门名称判断；系统管理员不在可见范围内 |
| 匿名显示 | 处置人员、调度员、系统管理员一律看到"匿名用户"；管理员查看真实身份走 `POST /api/admin/tickets/{id}/reporter-identity`（必填原因、写审计）。非匿名时处置人员看不到手机号，调度员看到脱敏手机号 |
| 照片存储（2026-12-07 变更） | **不用 MinIO，改为本地磁盘**：MinIO 官方镜像已拉不到（Docker Hub 仓库移除、quay.io 需登录、bitnami 下架；仅 chainguard/minio:latest 可拉但无法固定版本）。用户让选"最稳定可靠"的方案。`app/adapters/storage.py` 的 `LocalDiskStorage`（原子写入、存储键白名单防路径穿越），以后可加 S3 实现 |
| 照片读取 | `<image>` / `<img>` 不能带请求头 → 详情接口返回签名链接（JWT aud=file，含文件 id 与渠道，30 分钟）；也支持带登录凭证读取。读权限：上传者本人，或能查看引用该文件的工单且有权看其照片 |
| 上传校验 | 按文件头识别 JPG / PNG / WEBP（不信任客户端声明），≤2MB（`MAX_UPLOAD_BYTES`）；先写库再写文件 |
| 短信发送 | `queue_sms` 写 `sms_logs`（同事务）；定时任务 `process_pending` 发送，失败重试 3 次（1 / 5 / 15 分钟），首发 + 3 次仍失败为 failed；SKIP LOCKED 防多进程重复。模板默认值在 `notification/sms.py`，示例数据从这里写入系统参数 |
| 定时任务 | APScheduler BackgroundScheduler 随应用 lifespan 启停：短信 30 秒、自动归档 5 分钟 |
| 生产环境模拟短信 | 允许（学校短信 API 未到），启动时记警告 |
| 管理端依赖版本 | 全部固定精确版本：Vue 3.5.47、Vue Router 5.6.1、Pinia 4.1.0、Element Plus 2.14.9、axios 1.22.0、Vite 8.4.1、Vitest 5.1.2、vue-tsc 3.4.1。**TypeScript 用 5.9.3 而非最新 7.0**（7.0 为 Go 重写版，Vue 工具链兼容性未经充分检验） |
| 管理端路由 | Vite `base: '/admin/'`，history 模式；开发服务器 `/api` 代理到 `localhost:8000`。菜单角色：工作台、工单台账 → 调度员 + 系统管理员；基础配置、用户与权限、操作日志 → 仅系统管理员 |
| 管理端测试坑 | Vitest 须内联 Element Plus（`server.deps.inline`）：Node 直接加载时 async-validator 默认导出为对象，`el-form.validate()` 会静默判空表单为通过。浏览器打包不受影响 |
| Element Plus 引入方式 | 全量引入（包约 1.1MB / gzip 360KB），校内网可接受，`chunkSizeWarningLimit` 调到 1200；图标只引用到的 |
| 小程序依赖版本 | uni-app 固定 `3.0.0-5030420261029002`（一个多月前发布；最新 12-08 版太新未用），其插件锁定 Vite 5.2.8、Vue 3.4.21；sass 1.77.8、TypeScript 5.9.3、vue-tsc 2.2.12、vitest 1.6.1。package.json 不能设 `"type": "module"`（uni 插件是 CJS） |
| 小程序登录流程 | 启动时 `wx.login` → `/auth/login`；未绑定跳绑定页；凭证存本地（`hazard-mp-auth`）；401 时自动重新登录并重试一次，并发登录合并为一次；绑定凭证过期自动换新再试；后端要求改初始密码时 reLaunch 到改密页 |
| 小程序模拟登录 | 开发版默认发 `mock:devtools`（`VITE_MOCK_LOGIN_ID` 可改，设空用真实 wx.login）；发布版构建强制要求 `VITE_API_BASE` 为 HTTPS 且不能设模拟标识（`build-env.ts`） |
| 小程序接口方法 | 微信 wx.request 不支持 PATCH，`/api/mp` 接口只用 GET / POST / PUT / DELETE |
| 小程序组件 | 骨架只用内置组件，未引入 uni-ui；底部导航暂只有文字，图标待设计 |
| 部署结构 | 一个 Nginx 容器两个监听：8080 公网入口只放行 `/api/mp/*`（限流 30r/s、突发 60，`set_real_ip_from ${TRUSTED_PROXY}`）；8081 校内网入口提供 `/admin/`、`/api/admin/*`、`/health`，挂载 `intranet-acl.conf` 访问名单。后端、数据库不映射端口。HTTPS 由学校公网反向代理负责 |
| 客户端 IP | Nginx 把 `X-Forwarded-For` 覆盖为 `$remote_addr`（不追加），uvicorn `--proxy-headers --forwarded-allow-ips '*'`；冒烟测试验证伪造无效 |
| 后端镜像 | `python:3.13-slim`，按 `backend/requirements.lock`（与 venv 测试版本一致，有测试校验）安装，非 root（uid 10001），启动时自动迁移，默认单进程（定时任务随进程运行） |
| 管理端镜像 | Nginx 镜像多阶段构建：`node:24-alpine` 构建管理端，`nginx:1.28-alpine` 托管；构建上下文为仓库根目录（根 `.dockerignore` 只放行 admin/ 和 deploy/nginx/） |
| 数据卷 | 命名卷 `hazard_pgdata`、`hazard_storage`（照片），备份命令见 deploy/README.md |
| Nginx 错误格式 | 413 / 429 / 502–504 也返回 `{"error":{code,message}}`；`absolute_redirect off`（跳转不带容器内端口） |
| 并发接单 | 工单 version 乐观锁，后到者得 `TicketConflictError`（409，"工单已被他人处理，请刷新后重试"） |

## 4. 执行步骤（MVP 骨架）

状态：⬜ 未开始 ｜ 🔄 进行中 ｜ ✅ 完成

| # | 步骤 | 验证 | 状态 |
|---|---|---|---|
| 0 | 环境准备：用户从 docker.com 安装 Docker Desktop（本机没有 Homebrew）；之后用容器运行 PostGIS | `docker compose version` 可用，能连上数据库 | ✅ Docker 29.10.1 / Compose v5.8.1，守护进程正常 |
| 1 | 仓库结构：`backend/`、`admin/`、`miniprogram/`、`deploy/`，`.gitignore`、README | `git check-ignore` 抽查忽略规则 | ✅ |
| 2 | 后端工程：FastAPI、配置、数据库连接、统一错误格式、`/health`、模块目录、ruff + pytest | 测试和 ruff 通过 | ✅ 15 个测试通过 |
| 3 | 数据模型 + Alembic 首次迁移 + 示例数据初始化脚本 | 迁移可升级 / 回退 | ✅ 19 张表，46 个测试通过 |
| 4 | 工单状态机 + 进程内事件分发 | 覆盖全部合法 / 非法流转的单元测试 | ✅ 7×13 组合全覆盖，共 187 个测试通过 |
| 5 | 登录与权限：小程序 openid 绑定学工号（微信接口先用模拟实现）、管理端登录、JWT、角色、部门数据范围、匿名隐藏 | 登录、越权、匿名测试 | ✅ 248 个测试通过，真实服务冒烟通过 |
| 6 | 外部适配接口：短信、安全脑、孪生（模拟实现）；文件经后端中转存储（改为本地磁盘） | 适配器测试 | ✅ 291 个测试通过，真实服务上传 / 读取冒烟通过 |
| 7 | 管理端工程：Vite + Vue 3 + TS + Element Plus，登录、布局、路由守卫、请求封装、占位页 | vitest 冒烟测试 + 构建通过 | ✅ 36 个测试、类型检查、构建通过；与后端联调登录通过 |
| 8 | 小程序工程：uni-app，登录 / 绑定页、四个底部导航页、"我的"页处置入口、请求封装 | `build:mp-weixin` 通过，能在开发者工具打开 | ✅ 39 个测试、类型检查、开发版 / 发布版构建通过；与真实后端冒烟绑定登录通过；开发者工具待用户确认 |
| 9 | 部署编排：`deploy/docker-compose.yml`、Nginx 按 `/api/mp` 和 `/api/admin` 分流、`.env.example` | `deploy/smoke-test.sh` 实际构建启动并检查 | ✅ 冒烟测试 34 项全部通过；后端 294 个测试通过 |
| 10 | 更新 CLAUDE.md：安装、启动、测试（含单个测试）命令 | 逐条运行文档中的命令 | ✅ |

骨架之后：按设计文档逐个实现上报、派单、处置、评价、通知等业务接口和页面。

## 5. 文件地图

| 路径 | 作用 |
|---|---|
| `CLAUDE.md` | 给 Claude 的项目规则：每次改动必须提交 commit、必须写测试并全部通过；各子工程常用命令（含单个测试）与提交前验证；技术方向和全局设计约束；自动加载本文件 |
| `memory.md` | 本文件，跨会话交接记录 |
| `docs/MVP产品设计文档.md` | MVP 需求的唯一依据：范围、角色权限、状态机（5.3 节）、功能、数据模型、网络架构（9.1 节）、小程序上线前置条件（10.1 节）、待确认事项、验收场景 |
| `docs/全员隐患上报与处置系统 · 产品方案.pdf` | 原始产品方案和 20 条投标参数。纯图片 PDF，需渲染成图片再阅读 |
| `README.md` | 项目简介、目录结构、开发环境 |
| `backend/` | 后端工程，README 里有安装、启动、测试命令 |
| `backend/app/core/` | `config.py` 配置、`db.py` 引擎/会话/ORM 基类（含约束命名规则）、`orm.py` 主键/时间戳混入和枚举列、`errors.py` 统一错误格式、`security.py` 密码哈希 |
| `backend/app/api/` | `health.py`；`mp/`、`admin/` 两组路由汇总点 |
| `backend/app/modules/*/models.py` | 各模块表定义：account（User、UserRole）、config（Department、Building、Floor、Category、Setting）、files（StoredFile）、report（Report、ReportMedia）、ticket（Ticket、TicketEvent、TicketMedia、Feedback、TicketNoCounter，及 TicketStatus / TicketAction / RejectReason 枚举）、notification（Message、SmsLog）、audit（AuditLog） |
| `backend/app/core/tokens.py` | JWT 签发 / 校验（Audience：mp、admin、mp-bind） |
| `backend/app/adapters/storage.py` `sms.py` `safety_brain.py` `twin.py` | 存储（本地磁盘）、短信（模拟）、安全脑（未对接，返回空）、孪生（未对接，记日志）适配接口 |
| `backend/app/modules/files/service.py` `api.py` | 图片上传校验与保存、读取权限、签名链接；`POST /api/mp/files`、`GET /api/{mp,admin}/files/{id}` |
| `backend/app/modules/notification/sms.py` | 短信模板渲染、`queue_sms`、`process_pending`（重试） |
| `backend/app/core/scheduler.py` | 定时任务：短信发送、自动归档 |
| `backend/app/adapters/wechat.py` | 微信 code 换 openid：`MockWeChatAuth` / `RealWeChatAuth`（urllib 调 jscode2session），`get_wechat_auth` 依赖 |
| `backend/app/api/deps.py` | 鉴权依赖：`get_mp_user` / `get_admin_user`（仅校验登录）、`mp_user` / `admin_user`（另要求已改初始密码）、`require_roles` |
| `backend/app/modules/account/service.py` | `LocalPasswordProvider`（可替换认证提供方，含失败锁定）、绑定 / 解绑 / 改密码、密码强度规则 |
| `backend/app/modules/account/api_mp.py` `api_admin.py` `api_common.py` `schemas.py` | 两端账号接口：login、bind、unbind、change-password、me、管理员强制解绑 |
| `backend/app/modules/ticket/policy.py` | 数据可见范围 `ticket_scope`、`reporter_view` 匿名显示、`can_view_photos` 限定照片、`mask_phone` |
| `backend/app/modules/ticket/api_admin.py` | 查看匿名上报人真实身份（仅系统管理员，必填原因，写审计） |
| `backend/app/modules/audit/service.py` | `write_audit` 与操作类型常量 |
| `backend/app/core/events.py` | 进程内事件总线 `bus`（事务内 / 提交后两类订阅者） |
| `backend/app/core/clock.py` | 统一取当前时间、本地日期（测试可替换） |
| `backend/app/modules/ticket/state_machine.py` | 合法流转表、`resolve()`、`allowed_actions()` |
| `backend/app/modules/ticket/service.py` | 工单全部操作：派单、改派、驳回、修正类型、接单、退回、处置、撤回、追加、评价、重办、自动归档；工单号生成 |
| `backend/app/modules/ticket/events.py` | `TicketChanged` 事件 |
| `backend/app/modules/report/service.py` | `submit_report`：校验（类型 / 楼栋楼层 / 描述 / 照片 / 坐标 / 1 分钟 3 条）并创建上报 + 工单 |
| `backend/app/modules/config/service.py` | 读系统参数（自动归档时长等） |
| `backend/app/models.py` | 汇总导入全部模型，供 Alembic 和测试使用 |
| `backend/alembic/` | 迁移环境（地址取应用配置）；`versions/` 下：首次迁移 `e8e23453e351`（含 PostGIS 扩展和操作日志防篡改触发器）、`2679e83e0645` 部门 `can_view_restricted` |
| `backend/app/scripts/seed.py` | 示例数据：4 部门、4 楼栋 21 楼层、4 类型、8 个参数（含短信模板）、7 个账号（密码 Hazard@2026）；可重复运行，不覆盖已有记录，prod 拒绝执行 |
| `backend/tests/` | `conftest.py`（切到测试库、自动迁移、`db` / `campus` / `published` 夹具）、`factories.py`（含完整测试场景 `Campus`）；health、错误格式、应用、迁移、模型约束、密码哈希、示例数据、状态机、事件总线、工单流程测试 |
| `deploy/docker-compose.yml` `.env.example` | 生产编排与环境变量示例 |
| `deploy/nginx/` | Nginx 镜像（含管理端构建）、配置模板、代理 / 安全头 / 错误格式片段、校内网访问名单 |
| `deploy/smoke-test.sh` | 部署冒烟测试：项目名 hazard-smoke、端口 18080/18081，测完销毁 |
| `backend/Dockerfile` `docker-entrypoint.sh` `requirements.lock` | 后端生产镜像、启动脚本（先迁移）、运行时依赖锁定 |
| `deploy/docker-compose.dev.yml` | 本地开发用 PostGIS（5432，账号 hazard/hazard）；`deploy/dev/initdb/` 建测试库 |
| `admin/` | 管理端工程，README 有命令、结构和约定。`src/api/http.ts` 请求封装、`src/stores/auth.ts` 登录状态、`src/router/{menu,guard,index}.ts` 菜单 / 守卫 / 路由、`src/layouts/AdminLayout.vue` 布局、`src/views/` 登录 / 改密 / 占位 / 无权限 / 404 |
| `miniprogram/` | 小程序工程，README 有命令、开发者工具导入步骤、环境变量和约定。`src/api/request.ts` 请求 / 上传封装、`src/stores/auth.ts` 登录流程、`src/utils/routes.ts` 页面路径与跳转、`src/pages/` 四个 tab 页 + 绑定 / 改密 / 处置工作台、`build-env.ts` 发布版构建检查、`tests/setup.ts` 模拟 uni 与后端 |
| `.gitignore` | 忽略 venv、缓存、`node_modules`、`dist/`、`.env`（保留 `.env.example`）、`deploy/data/`、小程序 `project.private.config.json` |

## 6. 待办与待确认

**用户待办：** 无。

**本机注意：** Docker Desktop 已在 `~/.zprofile` 中把 `~/.docker/bin` 加入 PATH，新终端可直接用 `docker`。

**需学校 / 外部确认（详见设计文档第 12 节）：** 短信 API、小程序主体与备案、统一认证协议、安全脑和孪生文档、外部地图访问、部门 / 楼栋 / 调度员清单、匿名是否计积分、公网入口方案、内容安全要求。

**本机环境：** Python 3.15 和 3.13（python.org 安装）、Node 26、npm 11、Docker Desktop；没有 Homebrew、本机 PostgreSQL。

## 7. 会话记录

### 2026-11-24
- 读取产品方案 PDF（纯图片，用 pypdfium2 渲染成图片阅读），梳理出完整系统架构和实现思路。
- 确认：AI 不自研，安全脑 / 孪生无文档，统一身份认证，约 1.2 万师生，后端 Python。
- 确定 MVP 范围，产出 `docs/MVP产品设计文档.md` v0.1（commit `4807050`）。
- 确认：统一认证先预留，通知用学校短信 API，处置人员用手机处置，匿名为"对处置人匿名、系统内实名"。
- 完善 `CLAUDE.md`（commit `f46491f`）。
- 给出 MVP 骨架搭建步骤（第 4 节），等待用户确认开工前的三个问题。

### 2026-12-06
- 决定：移动端只做微信小程序并上线，管理端做 Web。
- 确认 uni-app 可编译为 `dist/*/mp-weixin` 后导入微信开发者工具。
- 由此调整：登录改为 openid 绑定学工号；接口按 `/api/mp`、`/api/admin` 分流，只有小程序接口对公网开放；照片改为经后端中转上传；新增小程序上线前置条件。
- 设计文档升级到 v0.2；更新 CLAUDE.md；新建本文件（commit `0c94f36`）。骨架步骤中的移动端目录改名为 `miniprogram/`。
- 确认本地开发环境：数据库用 Docker，Python 依赖用 venv + pip，Python 版本按 `>=3.12`。
- 应用户要求，提交删除 `docs/` 下两个旧文档（产品方案总结、实现思路与系统架构），内容已被 MVP 设计文档取代，需要时可从 commit `cdcee61` 找回。
- 项目状态更新为**准备就绪**。

### 2026-12-06（续）
- 用户已安装 Docker Desktop，确认可用（CLI 在 `~/.docker/bin/`）。
- 开工前确认：Python 用 3.13；直接提交到 master；每步完成后停下确认；AppID 暂用 `touristappid`。
- 完成步骤 1：四个子工程目录（各含 README）、根 README、完善 `.gitignore`。
- 用户已安装 Python 3.13（3.13.17）；确认 `docker` 在新终端可用。
- 完成步骤 2：后端工程（FastAPI 0.165、SQLAlchemy 2.0、psycopg 3），开发 PostGIS 容器 + 测试库，ruff 通过，15 个测试通过，本地 uvicorn 启动后 `/health` 返回正常。
- 测试客户端依赖改用 `httpx2`（新版 Starlette 已弃用 `httpx`）。

### 2026-12-07
- 完成步骤 3：19 张表的模型、Alembic 首次迁移（升级 / 回退 / `alembic check` 均通过）、示例数据脚本（开发库已初始化）。46 个测试通过。
- 在设计文档基础上补充了实现所需的表和字段（见第 3 节"数据模型补充"），并同步更新设计文档第 7 节。
- 完成步骤 4：状态机（纯数据流转表）、事件总线、工单服务全部操作、上报提交服务。187 个测试通过；用"故意改坏代码"验证了状态机和并发接单测试确实能发现问题。
- 测试清库由 TRUNCATE 改为逐表 DELETE，全量测试从 43 秒降到约 9 秒。
- 自定决定：修正隐患类型只允许在接单前（设计文档未明确）。
- 完成步骤 5：两端登录（小程序 openid 绑定 + 管理端密码）、JWT 凭证隔离与吊销、失败锁定、强制改初始密码、管理员强制解绑、数据可见范围 / 匿名 / 限定照片策略、查看匿名身份审计。248 个测试通过；凭证吊销和匿名隐藏的测试经"故意改坏"验证有效；本地服务冒烟通过。
- 新增依赖 PyJWT；新增迁移 `2679e83e0645`（部门 `can_view_restricted`），开发库已升级并给保卫处打开该开关。
- 完成步骤 6：存储 / 短信 / 安全脑 / 孪生适配接口，照片上传与鉴权读取（含签名链接），短信排队与重试，定时任务随应用启停。291 个测试通过；真实服务上传、读取照片冒烟通过。
- **变更：照片存储由 MinIO 改为本地磁盘**（MinIO 官方镜像已无法获取，用户授权选最稳定的方案），已同步 CLAUDE.md、设计文档、README。
- 新增依赖 python-multipart、APScheduler。
- 通知规则（哪个事件给谁发短信 / 站内消息）未做，留到业务阶段作为 TicketChanged 的订阅者实现。
- 完成步骤 7：管理端工程（登录、首次改密、布局与按角色菜单、路由守卫、请求封装、占位页）。36 个前端测试、类型检查、构建通过；Vite 开发服务器经代理与后端联调登录通过。
- 排查并修复测试环境问题：Element Plus 表单校验在 Vitest 中静默失效（async-validator 的 CJS/ESM 互操作），已通过内联 Element Plus 解决，并记入 README。

### 2026-12-09
- 完成步骤 8：小程序工程（uni-app，四个底部导航页、绑定页、改密码页、"我的"页按角色显示处置工作台入口、请求与上传封装、自动登录与凭证失效恢复）。39 个单元测试、类型检查、开发版 / 发布版构建通过；用小程序自身的登录代码对真实后端冒烟（绑定 → 重开自动登录 → 凭证失效自动恢复 → 解绑）通过，`guard01` 已恢复为未绑定。
- 发现：微信 wx.request 不支持 PATCH，已记入约定；本地存储需先 `toRaw`（测试发现直接存响应式代理会失败）。
- 用"故意改坏"验证了 401 重试、绑定凭证换新的测试有效。

### 2026-12-10
- 完成步骤 9：生产部署编排（Nginx 双入口分流、后端镜像、PostGIS、命名卷、日志轮转）、`deploy/.env.example`、部署文档（含备份、回滚）。新增 `backend/requirements.lock` 及一致性测试（后端 294 个测试通过）。
- 本机有 Docker，用 `deploy/smoke-test.sh` 实际构建并启动整套编排，34 项检查全部通过；过程中发现并修复：跳转地址带了容器内端口（改为 `absolute_redirect off`）。用"故意改坏 X-Forwarded-For"验证了 IP 伪造检查有效。
- 自定决定：校内网入口默认只绑定 127.0.0.1:8081，需按学校网络改 `INTRANET_BIND`；HTTPS 由学校公网反向代理负责（公网入口方案仍待学校确认）。- 完成步骤 10：CLAUDE.md 更新项目现状（骨架已完成），新增"常用命令"（开发数据库、后端、管理端、小程序、部署，含运行单个测试）和"提交前的验证"；文档中的命令已逐条运行验证。**MVP 骨架全部完成。**

### 2026-12-16
- 应用户要求，添加远程仓库 `origin`（https://github.com/L1nMu/GSJZ_RD.git），以提交说明“第一版MVP”将本地 `master` 推送到远程 `main` 分支。
