# deploy · 部署编排

单台服务器 + Docker Compose 私有化部署：Nginx + 后端 + PostgreSQL/PostGIS。照片存在后端的磁盘卷里，不对外暴露。

| 文件 | 作用 |
|---|---|
| `docker-compose.yml` | 生产编排 |
| `.env.example` | 生产环境变量示例，复制为 `deploy/.env` 填写（不提交） |
| `nginx/Dockerfile` | Nginx 镜像：构建管理端静态页面并打包进去（构建上下文为仓库根目录） |
| `nginx/templates/hazard.conf.template` | Nginx 配置：公网入口、校内网入口（启动时替换 `TRUSTED_PROXY`） |
| `nginx/snippets/` | 反向代理参数、安全响应头、统一格式的错误响应 |
| `nginx/intranet-acl.conf` | 校内网入口访问控制名单（挂载进容器，改完 reload 即可） |
| `smoke-test.sh` | 部署冒烟测试 |
| `docker-compose.dev.yml`、`dev/` | 本地开发只用的数据库（含测试库） |

后端镜像在 `backend/Dockerfile`，依赖版本锁定在 `backend/requirements.lock`。

## 网络结构

```
微信小程序 ─HTTPS─▶ 学校公网反向代理 ─▶ PUBLIC_BIND (Nginx :8080)   只放行 /api/mp/*
校内网浏览器 ──────────────────────▶ INTRANET_BIND (Nginx :8081) /admin/、/api/admin/*、/health
                                              │
                                     backend:8000（不映射端口）── db:5432（不映射端口）
                                              └── storage 卷（照片）
```

- **公网入口**只转发 `/api/mp/*`，其余一律 404。按客户端 IP 限流（30 次/秒，突发 60）；只信任 `TRUSTED_PROXY` 转发来的客户端 IP。
- **校内网入口**提供管理端页面和接口。端口务必绑定在校内网网卡地址上，再由 `intranet-acl.conf` 限制来源网段。
- Nginx 把 `X-Forwarded-For` 改写成它确认过的客户端 IP 再交给后端，审计日志里的 IP 不能被客户端伪造。
- 上传上限 3MB（后端另限单张图片 2MB）；Nginx 自身的 413 / 429 / 503 也返回统一错误格式，小程序可以直接显示中文提示。
- HTTPS 由学校公网反向代理负责；小程序后台需把该域名配置为 request、uploadFile 合法域名。如果改由本服务器直接对公网，需要另外给 8080 配置证书。

## 首次部署

```bash
cp deploy/.env.example deploy/.env      # 按注释填写：数据库密码、JWT_SECRET、微信 AppID/Secret、监听地址
docker compose -f deploy/docker-compose.yml --env-file deploy/.env up -d --build --wait
```

- 后端启动时自动执行数据库迁移（`alembic upgrade head`）。
- 生产环境强制 `WECHAT_MODE=real`，必须填真实的 AppID / AppSecret 才能启动。
- 示例数据脚本在生产环境拒绝执行。正式的部门、楼栋、隐患类型和账号需要按学校清单导入（导入方式在业务阶段实现）。
- 短信 API 接入前 `SMS_MODE=mock`，后端日志会提示短信不会真正发出。

## 日常运维

```bash
C="docker compose -f deploy/docker-compose.yml --env-file deploy/.env"
$C ps                                   # 状态
$C logs -f backend                      # 日志（每个容器最多保留 5×20MB）
$C up -d --build --wait                 # 更新代码后重新构建并重启
$C exec nginx nginx -s reload           # 修改访问控制名单后生效
curl http://<校内网地址>:8081/health    # 健康检查（含数据库）
```

回滚：部署前在 `.env` 中设置 `IMAGE_TAG`（如日期），出问题时改回上一个标签，执行 `$C up -d`。数据库迁移不会自动回退，回滚前先确认迁移是否兼容。

## 备份

数据在两个 Docker 卷里：`hazard_pgdata`（数据库）和 `hazard_storage`（照片），**两者都要定期备份**。

```bash
# 数据库
$C exec -T db pg_dump -U hazard -Fc hazard > backup/hazard-$(date +%F).dump
# 照片
docker run --rm -v hazard_storage:/data:ro -v "$PWD/backup":/backup alpine \
  tar czf /backup/storage-$(date +%F).tar.gz -C /data .
```

恢复数据库：`$C exec -T db pg_restore -U hazard -d hazard --clean < backup/xxx.dump`。

## 冒烟测试

```bash
bash deploy/smoke-test.sh
```

用独立的项目名（`hazard-smoke`）和端口（18080 / 18081）构建并启动整套生产编排，逐项检查后全部销毁，不影响开发数据库和正式部署。检查项：

- 公网入口只放行 `/api/mp/*`。
- 校内网入口的管理端页面、前端路由、缓存策略、安全响应头都正常。
- 访问控制名单生效。
- 客户端 IP 不能伪造。
- 数据库迁移已执行。
- 照片卷可写，后端以非 root 用户运行。
- 后端和数据库不对外映射端口。

首次运行需要下载镜像、构建，约几分钟。

## 本地开发数据库

```bash
docker compose -f deploy/docker-compose.dev.yml up -d
```

PostGIS 映射到 5432（账号 hazard/hazard），首次初始化时自动建测试库 `hazard_test`。照片存在 `backend/var/storage`。
