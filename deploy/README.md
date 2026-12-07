# deploy · 部署编排

Docker Compose 私有化部署（Nginx + 后端 + PostgreSQL/PostGIS + MinIO）。Nginx 按 `/api/mp` 和 `/api/admin` 分流；MinIO 只在内网。

本地开发时数据库和 MinIO 也由这里的 Compose 启动。编排文件在骨架第 9 步完成（开发用的数据库和 MinIO 会在第 2/3 步先加上）。
