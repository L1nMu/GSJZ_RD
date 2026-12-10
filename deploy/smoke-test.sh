#!/usr/bin/env bash
# 部署编排冒烟测试：用独立项目名和端口启动完整生产编排（构建镜像），逐项检查后全部销毁。
#
#   bash deploy/smoke-test.sh
#
# 检查：公网入口只放行 /api/mp/*；校内网入口提供管理端页面和 /api/admin/*；
# 访问控制名单生效；X-Forwarded-For 不能伪造；迁移已执行；照片卷可写；后端、数据库不对外暴露。
# 不影响开发环境（hazard-dev）和正式部署（hazard）。
set -euo pipefail

cd "$(dirname "$0")/.."
command -v docker >/dev/null || export PATH="$HOME/.docker/bin:$PATH"

PROJECT=hazard-smoke
PUBLIC_PORT=${SMOKE_PUBLIC_PORT:-18080}
INTRANET_PORT=${SMOKE_INTRANET_PORT:-18081}
P="http://127.0.0.1:${PUBLIC_PORT}"
I="http://127.0.0.1:${INTRANET_PORT}"

WORK=$(mktemp -d)
ENV_FILE="$WORK/smoke.env"
ACL_FILE="$WORK/intranet-acl.conf"
cp deploy/nginx/intranet-acl.conf "$ACL_FILE"
cat >"$ENV_FILE" <<EOF
POSTGRES_PASSWORD=$(openssl rand -hex 16)
JWT_SECRET=$(openssl rand -hex 32)
WECHAT_APPID=wx-smoke-test
WECHAT_SECRET=smoke-test-secret
PUBLIC_BIND=127.0.0.1:${PUBLIC_PORT}
INTRANET_BIND=127.0.0.1:${INTRANET_PORT}
INTRANET_ACL_FILE=${ACL_FILE}
IMAGE_TAG=smoke
EOF

compose() { docker compose -p "$PROJECT" -f deploy/docker-compose.yml --env-file "$ENV_FILE" "$@"; }

cleanup() {
  compose down -v --remove-orphans >/dev/null 2>&1 || true
  docker image rm hazard-backend:smoke hazard-nginx:smoke >/dev/null 2>&1 || true
  rm -rf "$WORK"
}
trap cleanup EXIT

PASS=0
FAIL=0
check() { # check <描述> <期望> <实际>
  if [[ "$3" == "$2" ]]; then
    PASS=$((PASS + 1)); echo "  ✓ $1"
  else
    FAIL=$((FAIL + 1)); echo "  ✗ $1（期望 $2，实际 $3）"
  fi
}
contains() { # contains <描述> <子串> <文本>
  if [[ "$3" == *"$2"* ]]; then
    PASS=$((PASS + 1)); echo "  ✓ $1"
  else
    FAIL=$((FAIL + 1)); echo "  ✗ $1（未包含 $2）：${3:0:200}"
  fi
}
status() { curl -s -o /dev/null -w '%{http_code}' "$@"; }
body() { curl -s "$@"; }
header() { curl -s -o /dev/null -D - "${@:2}" | tr -d '\r' | awk -v h="$(echo "$1" | tr A-Z a-z)" 'BEGIN{FS=": "} tolower($1)==h {print $2}'; }

echo "== 构建并启动（首次构建需要几分钟）"
compose up -d --build --wait --wait-timeout 300

echo "== 公网入口：只放行 /api/mp/*"
check "小程序接口转发到后端（未登录 401）" 401 "$(status "$P/api/mp/me")"
contains "后端统一错误格式" '"code":"UNAUTHORIZED"' "$(body "$P/api/mp/me")"
check "管理端接口不可访问" 404 "$(status "$P/api/admin/me")"
check "管理端登录不可访问" 404 "$(status -X POST "$P/api/admin/auth/login")"
check "管理端页面不可访问" 404 "$(status "$P/admin/")"
check "健康检查不对公网" 404 "$(status "$P/health")"
check "接口文档不对公网" 404 "$(status "$P/docs")"
BIG="$WORK/big.bin"
head -c $((4 * 1024 * 1024)) /dev/zero >"$BIG"
check "超大上传被 Nginx 拒绝" 413 "$(status -X POST -F "file=@$BIG" "$P/api/mp/files")"
contains "413 也是统一错误格式" '"code":"PAYLOAD_TOO_LARGE"' "$(body -X POST -F "file=@$BIG" "$P/api/mp/files")"

echo "== 校内网入口：管理端"
check "根路径跳转到管理端（相对路径）" "/admin/" "$(header Location "$I/")"
check "/admin 补斜杠" "/admin/" "$(header Location "$I/admin")"
check "管理端首页" 200 "$(status "$I/admin/")"
contains "管理端页面内容" '<div id="app">' "$(body "$I/admin/")"
check "首页不缓存" "no-cache" "$(header Cache-Control "$I/admin/")"
check "禁止被嵌入框架" "DENY" "$(header X-Frame-Options "$I/admin/")"
check "前端路由刷新不 404" 200 "$(status "$I/admin/tickets")"
ASSET=$(body "$I/admin/" | grep -o '/admin/assets/[^"]*\.js' | head -1)
check "静态资源" 200 "$(status "$I$ASSET")"
contains "静态资源长期缓存" "immutable" "$(header Cache-Control "$I$ASSET")"
check "不存在的静态资源 404" 404 "$(status "$I/admin/assets/nope.js")"
check "管理端接口转发到后端（未登录 401）" 401 "$(status "$I/api/admin/me")"
check "小程序接口不走校内网入口" 404 "$(status "$I/api/mp/me")"
contains "健康检查（含数据库）" '"database":"ok"' "$(body "$I/health")"

echo "== 客户端 IP 不能伪造"
status -X POST -H 'Content-Type: application/json' -H 'X-Forwarded-For: 1.2.3.4' \
  -d '{"staff_no":"smoke-nobody","password":"wrong"}' "$I/api/admin/auth/login" >/dev/null
IP=$(compose exec -T db psql -U hazard -d hazard -Atc \
  "select ip from audit_logs where action='login_failed' and target_id='smoke-nobody' order by id desc limit 1")
check "审计日志记录了登录失败" 1 "$([[ -n "$IP" ]] && echo 1 || echo 0)"
check "审计 IP 不是伪造值" 1 "$([[ "$IP" != "1.2.3.4" ]] && echo 1 || echo 0)"

echo "== 校内网访问控制名单"
echo "deny all;" >"$ACL_FILE"
compose exec -T nginx nginx -s reload >/dev/null 2>&1
sleep 1
check "名单外来源被拒绝" 403 "$(status "$I/admin/")"
check "名单不影响公网入口" 401 "$(status "$P/api/mp/me")"
cp deploy/nginx/intranet-acl.conf "$ACL_FILE"
compose exec -T nginx nginx -s reload >/dev/null 2>&1
sleep 1
check "恢复名单后可访问" 200 "$(status "$I/admin/")"

echo "== 后端与数据"
contains "数据库已迁移到最新版本" "(head)" "$(compose exec -T backend alembic current 2>/dev/null)"
check "照片卷可写（非 root 用户）" ok \
  "$(compose exec -T backend sh -c 'touch /data/storage/.w && rm /data/storage/.w && echo ok')"
check "后端以非 root 运行" hazard "$(compose exec -T backend whoami)"
# 未映射时 compose port 输出 ":0"
published() { compose port "$1" "$2" 2>/dev/null | grep -v ':0$' || true; }
check "后端不映射端口" "" "$(published backend 8000)"
check "数据库不映射端口" "" "$(published db 5432)"
check "公网入口已映射" "127.0.0.1:${PUBLIC_PORT}" "$(published nginx 8080)"
check "生产环境配置生效" prod "$(compose exec -T backend sh -c 'echo $APP_ENV')"

echo
echo "通过 $PASS 项，失败 $FAIL 项"
[[ $FAIL -eq 0 ]]
