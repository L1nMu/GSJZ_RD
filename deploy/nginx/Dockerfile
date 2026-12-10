# Nginx 镜像：内含管理端静态页面。构建上下文为仓库根目录（见 deploy/docker-compose.yml）。

# ---- 构建管理端 ----
FROM node:24-alpine AS admin-build
WORKDIR /src/admin
COPY admin/package.json admin/package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY admin/ ./
RUN npm run build

# ---- Nginx ----
FROM nginx:1.28-alpine
ENV TZ=Asia/Shanghai \
    TRUSTED_PROXY=127.0.0.1/32
RUN rm -f /etc/nginx/conf.d/default.conf
COPY deploy/nginx/templates/ /etc/nginx/templates/
COPY deploy/nginx/snippets/ /etc/nginx/snippets/
# 默认访问控制名单；部署时由 docker-compose.yml 挂载 deploy/nginx/intranet-acl.conf 覆盖
COPY deploy/nginx/intranet-acl.conf /etc/nginx/snippets/intranet-acl.conf
COPY --from=admin-build /src/admin/dist/ /usr/share/nginx/html/admin/
EXPOSE 8080 8081
