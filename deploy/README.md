# deploy · 部署编排

Docker Compose 私有化部署（Nginx + 后端 + PostgreSQL/PostGIS）。Nginx 按 `/api/mp` 和 `/api/admin` 分流；照片存在后端挂载的磁盘卷里，不对外暴露。

本地开发时数据库由 `docker-compose.dev.yml` 启动（照片存在 `backend/var/storage`）。生产编排文件在骨架第 9 步完成。
